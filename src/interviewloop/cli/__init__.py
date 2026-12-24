"""The ``interviewloop`` command line (``docs/cli.md``)."""

import argparse
import asyncio
import logging
import sys
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import (
    AbstractAsyncContextManager,
    AsyncExitStack,
    asynccontextmanager,
    contextmanager,
)
from dataclasses import dataclass, field
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from pydantic import ValidationError

from interviewloop.api.export import build_export
from interviewloop.checks.context import load_context
from interviewloop.checks.limits import load_limits
from interviewloop.checks.pacing import PacedProvider, Pacer
from interviewloop.checks.preflight import PreflightError, make_plan
from interviewloop.checks.report import render as render_check_report
from interviewloop.checks.runner import plan_units, run_checks, select
from interviewloop.checks.store import DayLedger, RunStore
from interviewloop.checks.suite import NAMES
from interviewloop.checks.types import CheckSetupError
from interviewloop.content_format import (
    ContentError,
    Rubric,
    find_role,
    load_pair,
    load_problem_rubrics,
    roles_dir_for,
)
from interviewloop.content_format.models import InterviewType
from interviewloop.doctor import DoctorSettings, HttpClient, diagnose, new_doctor_client
from interviewloop.doctor import render as render_doctor
from interviewloop.evaluator.evaluate import Evaluated, Evaluation, evaluate
from interviewloop.evaluator.facts import Facts, compute_facts
from interviewloop.evaluator.job import ProviderSource, pace_for
from interviewloop.evaluator.report import render
from interviewloop.evaluator.session_file import SessionFileError
from interviewloop.evaluator.store import EvaluationStore
from interviewloop.events import (
    CorruptEventError,
    Event,
    EventStore,
    SessionId,
    UnknownSessionError,
)
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.main import create_app
from interviewloop.mock import MockInterview, NextLine, StdinLines
from interviewloop.models.base import MissingKeyError, Provider, ProviderError, parse_spec
from interviewloop.models.factory import build_chain, build_provider, new_client, new_guard
from interviewloop.models.spend import PriceTable
from interviewloop.review import Finding, review_folder
from interviewloop.review.agreement import agreement_report, label_all
from interviewloop.review.critic import PROMPT_HASH as CRITIC_PROMPT_HASH
from interviewloop.review.families import require_different
from interviewloop.review.faults import Fault, apply_fault, load_faults
from interviewloop.review.generate import (
    ROUNDS,
    Counted,
    generate,
    generated_report,
    write_sessions,
    write_set,
)
from interviewloop.review.plans import TIERS
from interviewloop.review.revise import (
    MAX_ROUNDS,
    WRITER_PROMPT_HASH,
    Trial,
    describe,
    revise,
    run_trials,
    trials_report,
)
from interviewloop.review.run import (
    Failed,
    faults_report,
    folder_report,
    line,
    read_folders,
)
from interviewloop.server import ServerSetupError, build_parts, check_host
from interviewloop.session import (
    Clock,
    HintTiming,
    SessionService,
    SystemClock,
    import_session,
)
from interviewloop.settings import InterviewSettings, Settings, SpeechSettings, StorageSettings
from interviewloop.simulate.command import (
    SimulationSetupError,
    SimulationStoppedError,
    new_run_id,
    run_simulation,
)
from interviewloop.simulate.runner import render_report
from interviewloop.speech.base import SpeechToText, Voice
from interviewloop.speech.factory import build_speech

logger = logging.getLogger(__name__)

PROBLEMS_DIR = Path("content/problems")
# Never fixtures/ itself, which holds the hand-labelled sessions.
GENERATED_DIR = Path("fixtures/generated")
# Gemini's free tier allows 15 requests a minute.

LOG_NAME = "interviewloop.log"
LOG_BYTES = 5_000_000


class Connection:
    """A provider, and a way to read this month's paid spend."""

    def __init__(self, provider: Provider, month_spend_usd: Callable[[], float], cap_usd: float):
        self.provider = provider
        self.month_spend_usd = month_spend_usd
        self.cap_usd = cap_usd


Connect = Callable[[str], AbstractAsyncContextManager[Connection]]
RunServer = Callable[[FastAPI, str, int], Awaitable[None]]
# Builds speech to text and the voice, or raises MissingKeyError when it cannot.
SpeechSource = Callable[[], tuple[SpeechToText, Voice]]


def speech_with_settings() -> tuple[SpeechToText, Voice]:
    return build_speech(SpeechSettings(), new_guard(Settings()))


@asynccontextmanager
async def connect_with_settings(spec: str) -> AsyncIterator[Connection]:
    settings = Settings()
    guard = new_guard(settings)
    async with new_client() as client:
        provider = build_chain(spec, settings, client, guard)
        yield Connection(provider, guard.month_total_usd, settings.spend_cap_usd)


@asynccontextmanager
async def connect_exact_with_settings(spec: str) -> AsyncIterator[Connection]:
    """The named model only. A check must never fall back to another model."""
    settings = Settings()
    guard = new_guard(settings)
    async with new_client() as client:
        provider = build_provider(spec, settings, client, guard)
        yield Connection(provider, guard.month_total_usd, settings.spend_cap_usd)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="interviewloop")
    commands = parser.add_subparsers(dest="command", required=True)
    imp = commands.add_parser("import", help="check a session file and add it to the database")
    imp.add_argument("session_file", type=Path)
    imp.add_argument("--db", type=Path, default=None, help="database file")
    exp = commands.add_parser(
        "export", help="write feedback, disputes, problem ids and levels to one file to send"
    )
    exp.add_argument("--out", type=Path, required=True, help="the file to write")
    exp.add_argument("--db", type=Path, default=None, help="database file")
    exp.add_argument(
        "--transcripts", action="store_true", help="also include what was said in each interview"
    )
    ev = commands.add_parser("evaluate", help="score a session three times and print the report")
    ev.add_argument("session_id")
    ev.add_argument(
        "--model", required=True, help="provider:model, for example gemini:gemini-3.1-flash-lite"
    )
    ev.add_argument("--db", type=Path, default=None, help="database file")
    ev.add_argument("--problem-dir", type=Path, default=None, help="default content/problems/<id>")
    ev.add_argument("--out", type=Path, default=None, help="also write the report as JSON")
    sv = commands.add_parser("serve", help="run the server for the web app on this machine")
    sv.add_argument("--host", default="127.0.0.1", help="only 127.0.0.1 is allowed")
    sv.add_argument("--port", type=int, default=8000)
    sv.add_argument("--model", default=None, help="provider:model for the interviewer")
    sv.add_argument("--db", type=Path, default=None, help="database file")
    sv.add_argument("--problems-dir", type=Path, default=PROBLEMS_DIR)
    sv.add_argument("--web-dir", type=Path, default=Path("web/dist"), help="the built web app")
    mk = commands.add_parser("mock", help="sit a mock interview in the terminal")
    mk.add_argument("problem_id")
    mk.add_argument("--model", required=True, help="provider:model, used for the interviewer")
    mk.add_argument("--db", type=Path, default=None, help="database file")
    mk.add_argument("--problems-dir", type=Path, default=PROBLEMS_DIR)
    mk.add_argument("--no-score", action="store_true", help="save the session, do not score it")
    sim = commands.add_parser("simulate", help="run scripted candidates against the interviewer")
    sim.add_argument("--runs", type=int, default=None, help="scripted runs, default 20")
    sim.add_argument("--model", default=None, help="provider:model, default the interviewer model")
    sim.add_argument("--run-id", default=None, help="resume this run, or name a new one")
    sim.add_argument("--max-spend-usd", type=float, default=1.0, help="stop after this much spend")
    source = sim.add_mutually_exclusive_group()
    source.add_argument("--scripts-dir", type=Path, default=Path("fixtures/scripts"))
    source.add_argument(
        "--sessions",
        type=Path,
        nargs="+",
        default=(),
        metavar="FILE",
        help="replay these planted or generated sessions, once each, instead of the scripts",
    )
    sim.add_argument("--problems-dir", type=Path, default=PROBLEMS_DIR)
    sim.add_argument("--runs-dir", type=Path, default=Path("check-runs/simulate"))
    doc = commands.add_parser(
        "doctor", help="say which key is missing or refused and whether the web app is built"
    )
    doc.add_argument("--web-dir", type=Path, default=Path("web/dist"), help="the built web app")
    doc.add_argument(
        "--offline", action="store_true", help="only check that keys are set, ask no provider"
    )
    chk = commands.add_parser("check", help="run the six evaluator checks on a model")
    chk.add_argument("--model", required=True, help="provider:model")
    chk.add_argument("--run-id", default=None, help="resume this run, or name a new one")
    chk.add_argument("--only", nargs="+", choices=NAMES, default=None, help="run only these checks")
    chk.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="units to run at once. Calls are still spaced to the model's requests per minute",
    )
    chk.add_argument("--yes-spend", action="store_true", help="allow a paid model")
    chk.add_argument("--fixtures", type=Path, default=Path("fixtures"))
    chk.add_argument("--runs-dir", type=Path, default=Path("check-runs"))
    chk.add_argument("--limits", type=Path, default=Path("check_limits.toml"))
    rv = commands.add_parser("review", help="check a problem folder against the content rules")
    rv.add_argument("problem_folder", type=Path, nargs="?")
    rv.add_argument("--critic", default=None, help="provider:model that reads the content")
    rv.add_argument("--faults", type=Path, default=None, help="measure the critic on these faults")
    rv.add_argument("--yes-spend", action="store_true", help="allow a paid model")
    rv.add_argument(
        "--revise",
        action="store_true",
        help="have --writer revise a copy of the folder until --critic finds no error",
    )
    rv.add_argument(
        "--generate",
        action="store_true",
        help="write three planted sessions for the folder's rubric to fixtures/generated/",
    )
    rv.add_argument("--level", choices=("mid", "senior"), default="senior", help="for --generate")
    rv.add_argument("--writer", default=None, help="provider:model that writes")
    rv.add_argument("--verifier", default=None, help="provider:model that labels them blind")
    rv.add_argument("--third", default=None, help="provider:model that decides disputes")
    rv.add_argument(
        "--label", type=Path, default=None, help="label this fixture set blind and compare"
    )
    rv.add_argument("--problems-dir", type=Path, default=PROBLEMS_DIR, help="used by --faults")
    rv.add_argument("--runs-dir", type=Path, default=Path("check-runs"))
    rv.add_argument("--limits", type=Path, default=Path("check_limits.toml"))
    return parser


def _say(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def _write(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def _complain(text: str) -> None:
    sys.stderr.write(text if text.endswith("\n") else text + "\n")


def _db_path(given: Path | None) -> Path:
    return given if given is not None else StorageSettings().db_path


def _import(args: argparse.Namespace) -> int:
    try:
        session_id = import_session(EventStore(_db_path(args.db)), args.session_file)
    except SessionFileError as exc:
        _complain(str(exc))
        return 1
    _say(session_id)
    return 0


def _review(args: argparse.Namespace) -> int:
    try:
        findings = review_folder(args.problem_folder)
    except (ValueError, OSError) as exc:  # ContentError, or a file that is not UTF-8
        _complain(str(exc))
        return 1
    for f in findings:
        _say(line(f))
    return 1 if any(f.severity == "error" for f in findings) else 0


async def _critic(args: argparse.Namespace, connect_exact: Connect) -> int:
    """The critic on one folder, or on each fault and each unchanged folder the faults use."""
    with tempfile.TemporaryDirectory() as scratch:
        try:
            # Everything is applied and loaded before the first call, so nothing is paid for a
            # run that cannot finish.
            parse_spec(args.critic)
            faults: tuple[Fault, ...] = ()
            rules: list[Finding] = []
            changed: dict[str, Path] = {}
            if args.faults is None:
                rules = review_folder(args.problem_folder)
                unchanged = {args.problem_folder.resolve().name: args.problem_folder}
            else:
                faults = load_faults(args.faults)
                unchanged = {f.problem: args.problems_dir / f.problem for f in faults}
                changed = {
                    f.id: apply_fault(f, args.problems_dir, Path(scratch) / f.id) for f in faults
                }
            rubrics = {n: len(load_problem_rubrics(d)[1]) for n, d in unchanged.items()}
            ledger = DayLedger(args.runs_dir / "calls-by-day.json")
            plan = make_plan(
                args.critic,
                len(unchanged) + len(changed),
                limit=load_limits(args.limits).get(args.critic),
                used_today=ledger.used_today(args.critic),
                prices=PriceTable.load(),
                yes_spend=args.yes_spend,
                calls_per_unit=1,
                if_over_quota="use fewer faults" if args.faults else "use another model",
            )
        except (ValueError, OSError) as exc:  # a fault, the content, the spec or the preflight
            _complain(str(exc))
            return 1
        _say(plan.describe())

        calls = 0

        def on_call() -> None:
            nonlocal calls
            calls += 1
            ledger.add(args.critic, 1)

        try:
            async with connect_exact(args.critic) as connection:
                provider = PacedProvider(connection.provider, Pacer(plan.pace_seconds))
                before = connection.month_spend_usd()
                base = await read_folders(provider, unchanged, on_call)
                seen = await read_folders(provider, changed, on_call)
                after = connection.month_spend_usd()
                cap = connection.cap_usd
        except ProviderError as exc:  # no key, or an unknown provider
            _complain(str(exc))
            return 1

    spend_line = (
        f"Paid spend this run ${after - before:.4f}. Month so far ${after:.4f} of ${cap:.2f}."
    )
    failed = any(isinstance(o, Failed) for o in [*base.values(), *seen.values()])
    if args.faults is None:
        (outcome,) = base.values()
        text = folder_report(
            args.problem_folder,
            rules,
            outcome,
            model=args.critic,
            calls=calls,
            spend_line=spend_line,
        )
        errors = [*rules, *([] if isinstance(outcome, Failed) else outcome.findings)]
        code = 1 if failed or any(f.severity == "error" for f in errors) else 0
    else:
        text = faults_report(
            faults,
            seen,
            base,
            rubrics,
            source=args.faults,
            model=args.critic,
            calls=calls,
            spend_line=spend_line,
        )
        code = 1 if failed else 0
    _save_report(_review_run(args), text)
    return code


def _review_run(args: argparse.Namespace) -> Path:
    out: Path = args.runs_dir / "review" / datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True)
    return out


def _save_report(out: Path, text: str) -> None:
    (out / "report.md").write_text(text, encoding="utf-8")
    _say(text)
    _say(f"Saved to {out / 'report.md'}.")


@dataclass
class _Named:
    """The named models, each paced and counted, and what the run spends."""

    providers: dict[str, Provider] = field(default_factory=dict)
    calls: int = 0
    spend_line: str = ""


@asynccontextmanager
async def _named_models(
    args: argparse.Namespace, connect_exact: Connect, units: dict[str, int]
) -> AsyncIterator[_Named]:
    """``units`` is one call each, by model. Every plan is made before any model is connected, so
    a run that cannot finish costs nothing."""
    ledger = DayLedger(args.runs_dir / "calls-by-day.json")
    limits = load_limits(args.limits)
    plans = {
        spec: make_plan(
            spec,
            pending,
            limit=limits.get(spec),
            used_today=ledger.used_today(spec),
            prices=PriceTable.load(),
            yes_spend=args.yes_spend,
            calls_per_unit=1,
            if_over_quota="use another model",
        )
        for spec, pending in units.items()
    }
    for spec, plan in plans.items():
        _say(f"{spec}: {plan.describe()}")

    named = _Named()

    def counted(spec: str) -> Callable[[], None]:
        def on_call() -> None:
            named.calls += 1
            ledger.add(spec, 1)

        return on_call

    async with AsyncExitStack() as stack:
        connections = {s: await stack.enter_async_context(connect_exact(s)) for s in plans}
        for spec, plan in plans.items():
            paced = PacedProvider(connections[spec].provider, Pacer(plan.pace_seconds))
            named.providers[spec] = Counted(paced, counted(spec))
        # Every model writes to one spend ledger, so any connection reads all of it.
        ledger_of = next(iter(connections.values()))
        before = ledger_of.month_spend_usd()
        yield named
        after, cap = ledger_of.month_spend_usd(), ledger_of.cap_usd
        named.spend_line = (
            f"Paid spend this run ${after - before:.4f}. Month so far ${after:.4f} of ${cap:.2f}."
        )


async def _generate(args: argparse.Namespace, connect_exact: Connect) -> int:
    specs = {"Writer": args.writer, "Verifier": args.verifier, "Third": args.third}
    try:
        require_different(list(specs.values()))
        problem, rubrics = load_problem_rubrics(args.problem_folder)
        if problem.interview_type not in ROUNDS:
            _complain(
                f"{problem.id} is a {problem.interview_type} round. Sessions are generated for "
                "case and behavioural rounds only."
            )
            return 1
        rubric = rubrics.get(args.level)
        if rubric is None:
            _complain(f"{problem.id} has no {args.level} rubric")
            return 1
        units = {spec: len(TIERS) for spec in specs.values()}
        async with _named_models(args, connect_exact, units) as named:
            generated = await generate(
                problem,
                rubric,
                writer=named.providers[args.writer],
                verifier=named.providers[args.verifier],
                third=named.providers[args.third],
            )
    except (ValueError, OSError, ProviderError) as exc:  # families, content, preflight, no key
        _complain(str(exc))
        return 1
    out = _review_run(args)
    write_sessions(out, generated)
    if not generated.blocked:
        write_set(GENERATED_DIR, generated)
    text = generated_report(
        generated,
        rubric,
        models=specs,
        calls=named.calls,
        spend_line=named.spend_line,
        written=GENERATED_DIR,
    )
    _save_report(out, text)
    return 1 if generated.blocked else 0


async def _label(args: argparse.Namespace, connect_exact: Connect) -> int:
    try:
        parse_spec(args.verifier)
        context = load_context(args.label, args.problems_dir)
        units = {args.verifier: len(context.cases)}
        async with _named_models(args, connect_exact, units) as named:
            labelled = await label_all(named.providers[args.verifier], context)
    except (ValueError, OSError, ProviderError) as exc:  # fixtures, the spec, preflight, no key
        _complain(str(exc))
        return 1
    text, passed = agreement_report(
        context,
        labelled,
        source=str(args.label),
        model=args.verifier,
        calls=named.calls,
        spend_line=named.spend_line,
    )
    _save_report(_review_run(args), text)
    return 0 if passed else 1


async def _revise(args: argparse.Namespace, connect_exact: Connect) -> int:
    """The writer-critic loop on one folder, or on a faulted copy for each planted fault."""
    with tempfile.TemporaryDirectory() as scratch:
        try:
            require_different([args.writer, args.critic])
            faults: tuple[Fault, ...] = ()
            if args.faults is None:
                review_folder(args.problem_folder)
                folders = {args.problem_folder.resolve().name: args.problem_folder}
            else:
                faults = load_faults(args.faults)
                folders = {
                    f.id: apply_fault(f, args.problems_dir, Path(scratch) / f.id) for f in faults
                }
            # One critic call more for each fault, to judge a last revision that no round read.
            units = {
                args.writer: MAX_ROUNDS * len(folders),
                args.critic: (MAX_ROUNDS + bool(faults)) * len(folders),
            }
            trials: tuple[Trial, ...] = ()
            async with _named_models(args, connect_exact, units) as named:
                writer = named.providers[args.writer]
                critic = named.providers[args.critic]
                out = _review_run(args)
                if faults:
                    trials = await run_trials(
                        faults,
                        folders,
                        out,
                        writer=writer,
                        critic=critic,
                        calls=lambda: named.calls,
                    )
                else:
                    revision = await revise(
                        args.problem_folder, out / "draft", writer=writer, critic=critic
                    )
        except (ValueError, OSError, ProviderError) as exc:  # families, content, preflight, key
            _complain(str(exc))
            return 1

    name = "planted faults" if faults else args.problem_folder.resolve().name
    head = [
        f"# Revision of {name}",
        "",
        f"- Writer: {args.writer}, prompt {WRITER_PROMPT_HASH}",
        f"- Critic: {args.critic}, prompt {CRITIC_PROMPT_HASH}",
        f"- Model calls: {named.calls}",
        f"- {named.spend_line}",
    ]
    if faults:
        body = [f"- Faults file: {args.faults}", *trials_report(trials, len(faults))]
        code = 0 if len(trials) == len(faults) and all(t.scored for t in trials) else 1
    else:
        body = describe(revision)
        code = 0 if revision.clean else 1
    _save_report(out, "\n".join([*head, *body]) + "\n")
    return code


def _review_command(args: argparse.Namespace, connect_exact: Connect) -> int:
    """One of: the rules, the critic, the critic on faults, revision, generation and blind
    labelling."""
    given = [args.problem_folder is not None, args.faults is not None, args.label is not None]
    if sum(given) != 1:
        _complain("give one of a problem folder, --faults or --label")
        return 1
    if args.revise:
        if args.writer is None or args.critic is None:
            _complain("--revise needs --writer and --critic")
            return 1
        if args.generate or args.label or args.verifier or args.third:
            _complain("--revise takes a problem folder or --faults, --writer and --critic")
            return 1
        return asyncio.run(_revise(args, connect_exact))
    if args.label is not None:
        if args.verifier is None:
            _complain("--label needs --verifier")
            return 1
        return asyncio.run(_label(args, connect_exact))
    if args.generate:
        if args.problem_folder is None or None in (args.writer, args.verifier, args.third):
            _complain("--generate needs a problem folder, --writer, --verifier and --third")
            return 1
        return asyncio.run(_generate(args, connect_exact))
    if args.writer or args.verifier or args.third:
        _complain("--writer needs --generate or --revise, --verifier and --third need --generate")
        return 1
    if args.critic is not None:
        return asyncio.run(_critic(args, connect_exact))
    if args.faults is not None:
        _complain("--faults needs --critic")
        return 1
    return _review(args)


async def _doctor(args: argparse.Namespace, http: HttpClient) -> int:
    settings = DoctorSettings()
    speech = SpeechSettings()
    if args.offline:
        result = await diagnose(settings, speech, args.web_dir, None)
    else:
        async with http() as client:
            result = await diagnose(settings, speech, args.web_dir, client)
    _write(render_doctor(result, args.web_dir))
    return 0 if result.ready else 1


def _export(args: argparse.Namespace) -> int:
    db = _db_path(args.db)
    if not db.exists():
        _complain(f"no database at {db}")
        return 1
    events = EventStore(db)
    service = SessionService(events, SystemClock(), {})
    out = build_export(
        service.logged(),
        EvaluationStore(db),
        transcripts=args.transcripts,
        exported_at=datetime.now(UTC),
    )
    args.out.write_text(out.model_dump_json(indent=2) + "\n", encoding="utf-8")
    included = "with" if args.transcripts else "without"
    _say(f"Wrote {len(out.sessions)} interviews {included} transcripts to {args.out}.")
    return 0


async def _run_uvicorn(app: FastAPI, host: str, port: int) -> None:
    config = uvicorn.Config(app, host=host, port=port, log_level="info", access_log=False)
    await uvicorn.Server(config).serve()


def _providers(connect: Connect) -> ProviderSource:
    """What the scoring job needs from `connect`: a provider, for the length of one evaluation."""

    @asynccontextmanager
    async def source(spec: str) -> AsyncIterator[Provider]:
        async with connect(spec) as connection:
            yield connection.provider

    return source


async def _voice(
    stack: AsyncExitStack, connect: Connect, speech: SpeechSource, settings: SpeechSettings
) -> tuple[Provider | None, tuple[SpeechToText, Voice] | None, str]:
    """The voice interviewer's provider and the speech parts, or why spoken interviews are off."""
    spec = settings.voice_interview_model
    try:
        parse_spec(spec)
        parts = speech()
        connection = await stack.enter_async_context(connect(spec))
    except (MissingKeyError, ValueError) as exc:
        return None, None, f"Spoken interviews are off: {exc}."
    return connection.provider, parts, f"Spoken interviews on, with model {spec}."


async def _serve(
    args: argparse.Namespace,
    connect: Connect,
    run_server: RunServer,
    clock: Clock,
    speech: SpeechSource,
) -> int:
    try:
        host = check_host(args.host)
        settings = Settings()
        speech_settings = SpeechSettings()
        spec = args.model or settings.interviewer_model
        parse_spec(spec)
        parse_spec(settings.evaluator_model)
    except (ServerSetupError, ValueError) as exc:
        _complain(str(exc))
        return 1
    async with AsyncExitStack() as stack:
        connection = await stack.enter_async_context(connect(spec))
        voice_provider, speech_parts, voice_line = await _voice(
            stack, connect, speech, speech_settings
        )
        try:
            parts = build_parts(
                connection.provider,
                problems_dir=args.problems_dir,
                store=EventStore(_db_path(args.db)),
                clock=clock,
                settings=InterviewSettings(),
                db_path=_db_path(args.db),
                scoring_source=_providers(connect),
                scoring_model=settings.evaluator_model,
                voice_provider=voice_provider,
                speech=speech_parts,
                voice_origins=speech_settings.voice_origins,
            )
        except ServerSetupError as exc:
            _complain(str(exc))
            return 1
        app = create_app(parts, args.web_dir)
        built = (
            "serving the web app"
            if args.web_dir.is_dir()
            else (f"no web app at {args.web_dir}, so only the API (run scripts/task.sh build)")
        )
        _say(f"InterviewLoop at http://{host}:{args.port} ({built}).")
        _say(f"Interviewer model {spec}. Scoring model {settings.evaluator_model}.")
        _say(voice_line)
        with _logging_to(_db_path(args.db).with_name(LOG_NAME)):
            await run_server(app, host, args.port)
    return 0


@contextmanager
def _logging_to(path: Path) -> Iterator[None]:
    """The app's own log lines, from INFO up, on the terminal and in ``path``."""
    app_log = logging.getLogger("interviewloop")
    handlers: list[logging.Handler] = [
        logging.StreamHandler(),
        RotatingFileHandler(path, maxBytes=LOG_BYTES, backupCount=1, encoding="utf-8"),
    ]
    level = app_log.level
    app_log.setLevel(logging.INFO)
    for handler in handlers:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        app_log.addHandler(handler)
    try:
        yield
    finally:
        app_log.setLevel(level)
        for handler in handlers:
            app_log.removeHandler(handler)
            handler.close()


async def _simulate(args: argparse.Namespace, connect: Connect) -> int:
    try:
        settings = Settings()
        spec = args.model or settings.interviewer_model
        parse_spec(spec)
    except ValueError as exc:
        _complain(str(exc))
        return 1
    run_id = args.run_id or new_run_id()
    async with connect(spec) as connection:
        try:
            report = await run_simulation(
                connection.provider,
                model=spec,
                runs=20 if args.runs is None else args.runs,
                sessions=args.sessions,
                run_id=run_id,
                out_dir=args.runs_dir,
                scripts_dir=args.scripts_dir,
                problems_dir=args.problems_dir,
                settings=InterviewSettings(),
                month_spend_usd=connection.month_spend_usd,
                max_spend_usd=args.max_spend_usd,
                say=_say,
            )
        except SimulationSetupError as exc:
            _complain(str(exc))
            return 1
        except SimulationStoppedError as exc:
            _say(f"Spend limit reached: {exc}. Resume with --run-id {run_id}.")
            return 1
    _say(render_report(report))
    return 0 if report.passed else 1


async def _score(
    connection: Connection,
    rubric: Rubric,
    events: list[Event],
    facts: Facts,
    pace_seconds: float,
    session_id: str,
) -> Evaluation:
    """Evaluate a stored session and print the report."""
    before = connection.month_spend_usd()
    evaluation = await evaluate(
        connection.provider, rubric, events, facts, pace_seconds=pace_seconds
    )
    after = connection.month_spend_usd()
    spend_line = (
        f"Paid spend this run ${after - before:.4f}. "
        f"Month so far ${after:.4f} of ${connection.cap_usd:.2f}."
    )
    _say(render(evaluation, rubric, spend_line=spend_line, session_id=session_id))
    return evaluation


async def _mock(
    args: argparse.Namespace, connect_exact: Connect, next_line: NextLine | None, clock: Clock
) -> int:
    problem_dir = args.problems_dir / args.problem_id
    try:
        problem, rubric = load_pair(problem_dir)
        guard = LeakGuard.from_folder(problem_dir)
        role = find_role(roles_dir_for(args.problems_dir), problem.id)
        parse_spec(args.model)
    except (ContentError, ValueError, OSError) as exc:
        _complain(str(exc))
        return 1
    settings = InterviewSettings()
    store = EventStore(_db_path(args.db))
    service = SessionService(store, clock, {problem.id: problem})
    timings: dict[InterviewType, HintTiming] = settings.hint_timings()
    async with connect_exact(args.model) as connection:
        interviewer = ModelInterviewer(
            connection.provider, {problem.id: guard}, timings, {problem.id: role}
        )
        extractor = StatedNumberExtractor(connection.provider)
        session_id = service.start(problem.id)
        _say(f"Session {session_id}. Answers are written to {_db_path(args.db)}.")
        mock = MockInterview(
            service, interviewer, extractor, problem, session_id, settings.reply_mode, _write
        )
        try:
            await mock.run(next_line or StdinLines())
        except KeyboardInterrupt:
            service.end(session_id)
        _say(f"\nSession {session_id} is saved.")
        if args.no_score:
            _say(f"Score it later with: interviewloop evaluate {session_id} --model {args.model}")
            return 0
        pace = pace_for(args.model)
        events = store.read(session_id)
        facts = compute_facts(events, problem)
        evaluation = await _score(connection, rubric, events, facts, pace, session_id)
    return 0 if isinstance(evaluation, Evaluated) else 1


async def _evaluate(args: argparse.Namespace, connect: Connect) -> int:
    session_id = SessionId(args.session_id)
    store = EventStore(_db_path(args.db))
    try:
        meta = store.get_meta(session_id)
        events = store.read(session_id)
    except UnknownSessionError:
        _complain(f"no session with id {args.session_id}")
        return 1
    except CorruptEventError as exc:
        _complain(str(exc))
        return 1
    problem_dir = args.problem_dir or PROBLEMS_DIR / meta.problem_id
    try:
        problem, rubrics = load_problem_rubrics(problem_dir)
    except ContentError as exc:
        _complain(str(exc))
        return 1
    rubric = rubrics.get(meta.job_level)
    if rubric is None:
        _complain(f"{problem.id} has no {meta.job_level} rubric, the session's job level")
        return 1
    facts = compute_facts(events, problem)
    try:
        parse_spec(args.model)
    except ValueError as exc:
        _complain(str(exc))
        return 1
    pace = pace_for(args.model)

    async with connect(args.model) as connection:
        evaluation = await _score(connection, rubric, events, facts, pace, args.session_id)
    if args.out is not None:
        args.out.write_text(evaluation.model_dump_json(indent=2), encoding="utf-8")
    return 0 if isinstance(evaluation, Evaluated) else 1


async def _check(args: argparse.Namespace, connect_exact: Connect) -> int:
    try:
        ctx = load_context(args.fixtures, PROBLEMS_DIR)
        parse_spec(args.model)
    except (CheckSetupError, ValueError) as exc:
        _complain(str(exc))
        return 1
    if args.concurrency < 1:
        _complain("--concurrency must be at least 1")
        return 1
    checks = select(args.only)
    run_id = args.run_id or datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    store = RunStore(args.runs_dir / run_id)
    pending = len([k for k in plan_units(ctx, checks) if k not in store.load()])
    ledger = DayLedger(args.runs_dir / "calls-by-day.json")
    try:
        plan = make_plan(
            args.model,
            pending,
            limit=load_limits(args.limits).get(args.model),
            used_today=ledger.used_today(args.model),
            prices=PriceTable.load(),
            yes_spend=args.yes_spend,
        )
    except PreflightError as exc:
        _complain(str(exc))
        return 1
    _say(f"Run {run_id}. {plan.describe()}")
    async with connect_exact(args.model) as connection:
        before = connection.month_spend_usd()
        outcome = await run_checks(
            ctx,
            connection.provider,
            store,
            checks,
            pace_seconds=plan.pace_seconds,
            concurrency=args.concurrency,
        )
        after = connection.month_spend_usd()
    ledger.add(args.model, outcome.calls_made)
    spend_line = (
        f"Paid spend this run ${after - before:.4f}. "
        f"Month so far ${after:.4f} of ${connection.cap_usd:.2f}."
    )
    text = render_check_report(outcome, spec=args.model, run_id=run_id, spend_line=spend_line)
    (args.runs_dir / run_id).mkdir(parents=True, exist_ok=True)
    (args.runs_dir / run_id / "report.md").write_text(text, encoding="utf-8")
    _say(text)
    ok = all(r.passed for r in outcome.results) and outcome.stopped is None
    return 0 if ok else 1


def main(
    argv: list[str] | None = None,
    *,
    connect: Connect = connect_with_settings,
    connect_exact: Connect = connect_exact_with_settings,
    next_line: NextLine | None = None,
    clock: Clock | None = None,
    run_server: RunServer = _run_uvicorn,
    speech: SpeechSource = speech_with_settings,
    http: HttpClient = new_doctor_client,
) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "simulate" and args.sessions and args.runs is not None:
        parser.error("--runs cannot be used with --sessions, which runs each file once")
    try:
        if args.command == "import":
            return _import(args)
        if args.command == "export":
            return _export(args)
        if args.command == "review":
            return _review_command(args, connect_exact)
        if args.command == "doctor":
            return asyncio.run(_doctor(args, http))
        if args.command == "serve":
            return asyncio.run(_serve(args, connect, run_server, clock or SystemClock(), speech))
        if args.command == "mock":
            return asyncio.run(_mock(args, connect_exact, next_line, clock or SystemClock()))
        if args.command == "simulate":
            return asyncio.run(_simulate(args, connect))
        if args.command == "check":
            return asyncio.run(_check(args, connect_exact))
        return asyncio.run(_evaluate(args, connect))
    except ValidationError as exc:
        # Missing keys or a bad setting, found when settings load.
        first = exc.errors(include_url=False, include_input=False)[0]
        _complain(f"settings error: {first['msg']}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
