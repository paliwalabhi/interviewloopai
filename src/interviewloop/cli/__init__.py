"""The ``interviewloop`` command line (``docs/cli.md``)."""

import argparse
import asyncio
import logging
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import (
    AsyncExitStack,
    asynccontextmanager,
    contextmanager,
)
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from pydantic import ValidationError

from interviewloop.api.export import build_export
from interviewloop.checks.context import load_context
from interviewloop.checks.limits import load_limits
from interviewloop.checks.preflight import PreflightError, make_plan
from interviewloop.checks.report import render as render_check_report
from interviewloop.checks.runner import plan_units, run_checks, select
from interviewloop.checks.store import DayLedger, RunStore
from interviewloop.checks.suite import NAMES
from interviewloop.checks.types import CheckSetupError
from interviewloop.cli.common import Connect, _complain, _say
from interviewloop.cli.common import Connection as Connection
from interviewloop.cli.review import _review_command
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
from interviewloop.models.base import MissingKeyError, Provider, parse_spec
from interviewloop.models.factory import build_chain, build_provider, new_client, new_guard
from interviewloop.models.spend import PriceTable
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
# Gemini's free tier allows 15 requests a minute.

LOG_NAME = "interviewloop.log"
LOG_BYTES = 5_000_000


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


def _write(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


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
