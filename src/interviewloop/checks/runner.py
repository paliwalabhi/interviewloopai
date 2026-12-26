"""Run the planned units that have no saved result, then judge every check."""

import asyncio
import hashlib
import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from interviewloop.checks.pacing import PacedProvider, Pacer
from interviewloop.checks.store import RunStore
from interviewloop.checks.suite import CHECKS
from interviewloop.checks.types import Check, CheckResult, Context, Results, Unit, Versions
from interviewloop.evaluator import prompt as evaluator_prompt
from interviewloop.evaluator.evaluate import Evaluated, Evaluation, Failed, evaluate
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.schema import findings_model
from interviewloop.models.base import Provider
from interviewloop.models.retry import Sleep

logger = logging.getLogger(__name__)

CALLS_PER_UNIT = 3
TRANSIENT = "model call failed"


@dataclass(frozen=True)
class RunOutcome:
    results: list[CheckResult]
    evaluations: Results
    calls_made: int
    stopped: str | None


def select(names: Sequence[str] | None) -> tuple[Check, ...]:
    """The named checks. ``quotes`` alone means all, because it needs their evaluations."""
    if not names or set(names) == {"quotes"}:
        return CHECKS
    return tuple(c for c in CHECKS if c.name in names)


def plan_units(ctx: Context, checks: Sequence[Check]) -> dict[str, Unit]:
    units: dict[str, Unit] = {}
    for check in checks:
        for unit in check.plan(ctx):
            units.setdefault(unit.key, unit)
    return units


def unit_versions(ctx: Context, model: str) -> dict[str, Versions]:
    """What ``model`` would produce every unit of every check with, by unit key.

    The prompt is hashed as the model gets it, with the session in it. So a reworded question or
    an edited session counts as another prompt, also when no version number moved."""
    versions: dict[str, Versions] = {}
    for key, unit in plan_units(ctx, CHECKS).items():
        case = ctx.cases[unit.session]
        events = list(unit.events)
        # The rubric version is compared on its own, so it stays out of the hash.
        rubric = case.rubric.model_copy(update={"version": ""})
        asked = "\n".join(
            (
                evaluator_prompt.SYSTEM_PROMPT,
                json.dumps(findings_model(rubric).model_json_schema(), sort_keys=True),
                evaluator_prompt.build_user_message(
                    rubric, compute_facts(events, case.problem), events
                ),
            )
        )
        versions[key] = Versions(
            model=model,
            prompt=hashlib.sha256(asked.encode()).hexdigest(),
            rubric=case.rubric.version,
        )
    return versions


def _transient(evaluation: Evaluation) -> bool:
    return isinstance(evaluation, Failed) and any(TRANSIENT in r for r in evaluation.reasons)


async def run_checks(
    ctx: Context,
    provider: Provider,
    store: RunStore,
    checks: Sequence[Check],
    *,
    pace_seconds: float = 0.0,
    sleep: Sleep = asyncio.sleep,
    concurrency: int = 1,
    stop_after_units: int | None = None,
    on_unit: Callable[[str, Evaluation], None] | None = None,
) -> RunOutcome:
    """Run the units with no saved result, ``concurrency`` at a time.

    ``pace_seconds`` is the least time between two call starts across all workers, so the
    requests per minute limit holds at any concurrency."""
    units = plan_units(ctx, checks)
    done = store.load()
    pending = [(k, u) for k, u in units.items() if k not in done]
    stopped: str | None = None
    if stop_after_units is not None and len(pending) > stop_after_units:
        pending = pending[:stop_after_units]
        stopped = "stopped early on request"
    paced: Provider = (
        PacedProvider(provider, Pacer(pace_seconds, sleep=sleep)) if pace_seconds > 0 else provider
    )
    queue = iter(pending)
    calls_made = 0
    failure: str | None = None

    async def worker() -> None:
        nonlocal calls_made, failure
        for key, unit in queue:
            if failure is not None:
                return
            case = ctx.cases[unit.session]
            facts = compute_facts(list(unit.events), case.problem)
            evaluation = await evaluate(paced, case.rubric, list(unit.events), facts)
            calls_made += evaluation.calls
            if _transient(evaluation):
                failure = f"{key}: the model call failed. Run again with the same run id to resume."
                logger.warning("check run stopped: unit=%s", key)
                return
            store.append(key, evaluation)
            done[key] = evaluation
            if on_unit is not None:
                on_unit(key, evaluation)

    await asyncio.gather(*(worker() for _ in range(max(1, concurrency))))
    results = Results({k: (u, done[k]) for k, u in units.items() if k in done})
    judged = [_finish(c.judge(ctx, results), results) for c in checks]
    return RunOutcome(judged, results, calls_made, failure or stopped)


def _finish(result: CheckResult, results: Results) -> CheckResult:
    prefix = f"{result.name}/"
    calls = sum(e.calls for k, (_, e) in results.entries.items() if k.startswith(prefix))
    return result.model_copy(update={"calls": calls})


def totals(results: Results) -> tuple[int, int, int, list[str], set[str], set[str]]:
    """Calls, input tokens, output tokens, models, rubric versions and prompt hashes."""
    calls = tokens_in = tokens_out = 0
    models: list[str] = []
    versions: set[str] = set()
    hashes: set[str] = set()
    for _, evaluation in results.entries.values():
        calls += evaluation.calls
        tokens_in += evaluation.usage.input_tokens
        tokens_out += evaluation.usage.output_tokens
        if isinstance(evaluation, Evaluated):
            models += [m for m in evaluation.models if m not in models]
            versions.add(evaluation.rubric_version)
            hashes.add(evaluation.prompt_hash)
    return calls, tokens_in, tokens_out, models, versions, hashes
