"""How often a blind labeller agrees with labels that already exist."""

import logging

from interviewloop.checks.common import percent
from interviewloop.checks.planted import CORE_MATCH_BAR
from interviewloop.checks.types import Context
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.findings import RunFindings
from interviewloop.models.base import InvalidModelOutput, Provider, ProviderError
from interviewloop.review.labels import Unlabelled, blind_label

logger = logging.getLogger(__name__)


async def label_all(provider: Provider, context: Context) -> dict[str, RunFindings | Unlabelled]:
    """One blind labelling per session. A provider error other than a bad reply, such as a spent
    cap or a used quota, stops the calls."""
    done: dict[str, RunFindings | Unlabelled] = {}
    stopped: str | None = None
    for name, case in context.cases.items():
        if stopped:
            done[name] = Unlabelled((f"not run, after {stopped}",))
            continue
        facts = compute_facts(list(case.events), case.problem)
        try:
            done[name] = await blind_label(provider, case.rubric, list(case.events), facts)
        except ProviderError as exc:
            reason = type(exc).__name__
            logger.warning("labelling failed session=%s error=%s", name, reason)
            done[name] = Unlabelled((reason,))
            if not isinstance(exc, InvalidModelOutput):
                stopped = reason
    return done


def agreement_report(
    context: Context,
    labelled: dict[str, RunFindings | Unlabelled],
    *,
    source: str,
    model: str,
    calls: int,
    spend_line: str,
) -> tuple[str, bool]:
    """The report, and whether the core labels matched often enough (the planted check's bar)."""
    matched = total = 0
    differences: list[str] = []
    failures: list[str] = []
    for name, case in context.cases.items():
        given = labelled[name]
        if isinstance(given, Unlabelled):
            failures.append(f"- failed {name}: {'; '.join(given.reasons)}")
            continue
        for signal in case.rubric.signals:
            if signal.computed is not None:
                continue
            label = case.labels.signals[signal.id].answer
            answer = given.signals[signal.id].answer
            if signal.weight == "core":
                total += 1
                matched += answer == label
            if answer != label:
                differences.append(
                    f"- {name} {signal.id}: label {label}, verifier {answer} ({signal.weight})"
                )
    passed = not failures and total > 0 and matched / total >= CORE_MATCH_BAR
    score = (
        f"not scored, {len(failures)} of {len(context.cases)} sessions failed"
        if failures
        else percent(matched, total)
    )
    text = [
        "# Blind labelling of labelled sessions",
        "",
        f"- Sessions: {len(context.cases)} from {source}",
        f"- Model: {model}",
        f"- Model calls: {calls}",
        f"- {spend_line}",
        f"- Core labels matched: {score}",
        f"- Bar: {CORE_MATCH_BAR:.0%} ({'met' if passed else 'not met'})",
        *failures,
        "",
        "## Differences",
        *(differences or ["- none"]),
    ]
    return "\n".join(text) + "\n", passed
