"""``interviewloop review`` (``docs/content-review.md``)."""

import argparse
import asyncio
import tempfile
from collections.abc import AsyncIterator, Callable
from contextlib import (
    AsyncExitStack,
    asynccontextmanager,
)
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from interviewloop.checks.context import load_context
from interviewloop.checks.limits import load_limits
from interviewloop.checks.pacing import PacedProvider, Pacer
from interviewloop.checks.preflight import make_plan
from interviewloop.checks.store import DayLedger
from interviewloop.cli.common import Connect, _complain, _say, _spend_line
from interviewloop.cli.review_args import (
    Critic,
    Generate,
    Label,
    OneFolder,
    PlantedFaults,
    Revise,
    Rules,
    Spend,
    UsageError,
    parse_review,
)
from interviewloop.content_format import load_problem_rubrics
from interviewloop.models.base import Provider, ProviderError, parse_spec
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

# Never fixtures/ itself, which holds the hand-labelled sessions.
GENERATED_DIR = Path("fixtures/generated")


def _review(mode: Rules) -> int:
    try:
        findings = review_folder(mode.folder)
    except (ValueError, OSError) as exc:  # ContentError, or a file that is not UTF-8
        _complain(str(exc))
        return 1
    for f in findings:
        _say(line(f))
    return 1 if any(f.severity == "error" for f in findings) else 0


async def _critic(mode: Critic, connect_exact: Connect) -> int:
    """The critic on one folder, or on each fault and each unchanged folder the faults use."""
    with tempfile.TemporaryDirectory() as scratch:
        try:
            # Everything is applied and loaded before the first call, so nothing is paid for a
            # run that cannot finish.
            parse_spec(mode.critic)
            faults: tuple[Fault, ...] = ()
            rules: list[Finding] = []
            changed: dict[str, Path] = {}
            source = mode.source
            if isinstance(source, OneFolder):
                rules = review_folder(source.path)
                unchanged = {source.path.resolve().name: source.path}
            else:
                faults = load_faults(source.path)
                unchanged = {f.problem: source.problems_dir / f.problem for f in faults}
                changed = {
                    f.id: apply_fault(f, source.problems_dir, Path(scratch) / f.id) for f in faults
                }
            rubrics = {n: len(load_problem_rubrics(d)[1]) for n, d in unchanged.items()}
            ledger = DayLedger(mode.spend.runs_dir / "calls-by-day.json")
            plan = make_plan(
                mode.critic,
                len(unchanged) + len(changed),
                limit=load_limits(mode.spend.limits).get(mode.critic),
                used_today=ledger.used_today(mode.critic),
                prices=PriceTable.load(),
                yes_spend=mode.spend.yes_spend,
                calls_per_unit=1,
                if_over_quota="use fewer faults" if faults else "use another model",
            )
        except (ValueError, OSError) as exc:  # a fault, the content, the spec or the preflight
            _complain(str(exc))
            return 1
        _say(plan.describe())

        calls = 0

        def on_call() -> None:
            nonlocal calls
            calls += 1
            ledger.add(mode.critic, 1)

        try:
            async with connect_exact(mode.critic) as connection:
                provider = PacedProvider(connection.provider, Pacer(plan.pace_seconds))
                before = connection.month_spend_usd()
                base = await read_folders(provider, unchanged, on_call)
                seen = await read_folders(provider, changed, on_call)
                after = connection.month_spend_usd()
                cap = connection.cap_usd
        except ProviderError as exc:  # no key, or an unknown provider
            _complain(str(exc))
            return 1

    spend_line = _spend_line(before, after, cap)
    failed = any(isinstance(o, Failed) for o in [*base.values(), *seen.values()])
    if isinstance(source, OneFolder):
        (outcome,) = base.values()
        text = folder_report(
            source.path,
            rules,
            outcome,
            model=mode.critic,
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
            source=source.path,
            model=mode.critic,
            calls=calls,
            spend_line=spend_line,
        )
        code = 1 if failed else 0
    _save_report(_review_run(mode.spend), text)
    return code


def _review_run(spend: Spend) -> Path:
    out = spend.runs_dir / "review" / datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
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
    spend: Spend, connect_exact: Connect, units: dict[str, int]
) -> AsyncIterator[_Named]:
    """``units`` is one call each, by model. Every plan is made before any model is connected, so
    a run that cannot finish costs nothing."""
    ledger = DayLedger(spend.runs_dir / "calls-by-day.json")
    limits = load_limits(spend.limits)
    plans = {
        spec: make_plan(
            spec,
            pending,
            limit=limits.get(spec),
            used_today=ledger.used_today(spec),
            prices=PriceTable.load(),
            yes_spend=spend.yes_spend,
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
        named.spend_line = _spend_line(before, after, cap)


async def _generate(mode: Generate, connect_exact: Connect) -> int:
    specs = {"Writer": mode.writer, "Verifier": mode.verifier, "Third": mode.third}
    try:
        require_different(list(specs.values()))
        problem, rubrics = load_problem_rubrics(mode.folder)
        if problem.interview_type not in ROUNDS:
            _complain(
                f"{problem.id} is a {problem.interview_type} round. Sessions are generated for "
                "case and behavioural rounds only."
            )
            return 1
        rubric = rubrics.get(mode.level)
        if rubric is None:
            _complain(f"{problem.id} has no {mode.level} rubric")
            return 1
        units = {spec: len(TIERS) for spec in specs.values()}
        async with _named_models(mode.spend, connect_exact, units) as named:
            generated = await generate(
                problem,
                rubric,
                writer=named.providers[mode.writer],
                verifier=named.providers[mode.verifier],
                third=named.providers[mode.third],
            )
    except (ValueError, OSError, ProviderError) as exc:  # families, content, preflight, no key
        _complain(str(exc))
        return 1
    out = _review_run(mode.spend)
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


async def _label(mode: Label, connect_exact: Connect) -> int:
    try:
        parse_spec(mode.verifier)
        context = load_context(mode.fixtures, mode.problems_dir)
        units = {mode.verifier: len(context.cases)}
        async with _named_models(mode.spend, connect_exact, units) as named:
            labelled = await label_all(named.providers[mode.verifier], context)
    except (ValueError, OSError, ProviderError) as exc:  # fixtures, the spec, preflight, no key
        _complain(str(exc))
        return 1
    text, passed = agreement_report(
        context,
        labelled,
        source=str(mode.fixtures),
        model=mode.verifier,
        calls=named.calls,
        spend_line=named.spend_line,
    )
    _save_report(_review_run(mode.spend), text)
    return 0 if passed else 1


async def _revise(mode: Revise, connect_exact: Connect) -> int:
    """The writer-critic loop on one folder, or on a faulted copy for each planted fault."""
    with tempfile.TemporaryDirectory() as scratch:
        try:
            require_different([mode.writer, mode.critic])
            faults: tuple[Fault, ...] = ()
            source = mode.source
            if isinstance(source, OneFolder):
                review_folder(source.path)
                folders = {source.path.resolve().name: source.path}
            else:
                faults = load_faults(source.path)
                folders = {
                    f.id: apply_fault(f, source.problems_dir, Path(scratch) / f.id) for f in faults
                }
            # One critic call more for each fault, to judge a last revision that no round read.
            units = {
                mode.writer: MAX_ROUNDS * len(folders),
                mode.critic: (MAX_ROUNDS + bool(faults)) * len(folders),
            }
            trials: tuple[Trial, ...] = ()
            async with _named_models(mode.spend, connect_exact, units) as named:
                writer = named.providers[mode.writer]
                critic = named.providers[mode.critic]
                out = _review_run(mode.spend)
                if isinstance(source, PlantedFaults):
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
                        source.path, out / "draft", writer=writer, critic=critic
                    )
        except (ValueError, OSError, ProviderError) as exc:  # families, content, preflight, key
            _complain(str(exc))
            return 1

    name = "planted faults" if isinstance(source, PlantedFaults) else source.path.resolve().name
    head = [
        f"# Revision of {name}",
        "",
        f"- Writer: {mode.writer}, prompt {WRITER_PROMPT_HASH}",
        f"- Critic: {mode.critic}, prompt {CRITIC_PROMPT_HASH}",
        f"- Model calls: {named.calls}",
        f"- {named.spend_line}",
    ]
    if isinstance(source, PlantedFaults):
        body = [f"- Faults file: {source.path}", *trials_report(trials, len(faults))]
        code = 0 if len(trials) == len(faults) and all(t.scored for t in trials) else 1
    else:
        body = describe(revision)
        code = 0 if revision.clean else 1
    _save_report(out, "\n".join([*head, *body]) + "\n")
    return code


def _review_command(args: argparse.Namespace, connect_exact: Connect, problems_dir: Path) -> int:
    """One of: the rules, the critic, the critic on faults, revision, generation and blind
    labelling."""
    try:
        mode = parse_review(args, problems_dir)
    except UsageError as exc:
        _complain(str(exc))
        return 1
    match mode:
        case Rules():
            return _review(mode)
        case Critic():
            return asyncio.run(_critic(mode, connect_exact))
        case Revise():
            return asyncio.run(_revise(mode, connect_exact))
        case Generate():
            return asyncio.run(_generate(mode, connect_exact))
        case Label():
            return asyncio.run(_label(mode, connect_exact))
