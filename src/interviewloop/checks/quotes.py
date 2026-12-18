"""Quotes: every quote in every saved evaluation is found in the candidate's events."""

from interviewloop.checks.types import Check, CheckResult, Context, Results, Unit
from interviewloop.evaluator.quotes import check_quotes

NAME = "quotes"
QUOTE_KINDS = ("unknown_event", "not_candidate", "too_short", "not_found")


def plan(ctx: Context) -> list[Unit]:
    return []


def judge(ctx: Context, results: Results) -> CheckResult:
    errors: list[str] = []
    evaluations = quotes = retries = 0
    for key, (unit, evaluation) in results.entries.items():
        if evaluation.status == "failed":
            if any(kind in reason for reason in evaluation.reasons for kind in QUOTE_KINDS):
                errors.append(
                    f"{key}: the evaluation failed on quotes: {'; '.join(evaluation.reasons)}"
                )
            continue
        evaluations += 1
        retries += max(0, evaluation.calls - 3)
        for run in evaluation.runs:
            quotes += sum(
                len(f.evidence) for f in run.findings.signals.values() if f.answer == "present"
            )
            errors += [
                f"{key}: {e.where} seq {e.seq}: {e.kind}"
                for e in check_quotes(run.findings, list(unit.events))
            ]
    return CheckResult(
        name=NAME,
        passed=evaluations > 0 and not errors,
        numbers=(
            ("evaluations checked", str(evaluations)),
            ("quotes checked", str(quotes)),
            ("quote problems", str(len(errors))),
            ("retries after bad quotes", str(retries)),
        ),
        notes=tuple(errors) if evaluations else ("no evaluation to check",),
    )


CHECK = Check(NAME, plan, judge)
