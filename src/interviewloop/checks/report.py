"""The report the owner reads."""

from interviewloop.checks.runner import RunOutcome, totals
from interviewloop.evaluator.report import NOT_VALIDATED


def render(outcome: RunOutcome, *, spec: str, run_id: str, spend_line: str) -> str:
    calls, tokens_in, tokens_out, models, versions, hashes = totals(outcome.evaluations)
    verdict = "ALL PASS" if all(r.passed for r in outcome.results) else "NOT PASSING"
    lines = [
        f"# Evaluator check: {spec}",
        "",
        f"Run id {run_id}. Result: {verdict}.",
        f"Model versions seen: {', '.join(models) or 'none'}.",
        f"Prompt hash: {', '.join(sorted(h[:12] for h in hashes)) or 'none'}. "
        f"Rubric versions: {', '.join(sorted(versions)) or 'none'}.",
        f"Calls {calls}, input tokens {tokens_in}, output tokens {tokens_out}. {spend_line}",
    ]
    if outcome.stopped:
        lines.append(f"Stopped: {outcome.stopped}")
    for result in outcome.results:
        lines += [
            "",
            f"## {'PASS' if result.passed else 'FAIL'} {result.name} ({result.calls} calls)",
        ]
        lines += [f"- {label}: {value}" for label, value in result.numbers]
        if result.notes:
            lines += ["", "Misses and reasons:"]
            lines += [f"- {note}" for note in result.notes]
    lines += ["", NOT_VALIDATED, ""]
    return "\n".join(lines)
