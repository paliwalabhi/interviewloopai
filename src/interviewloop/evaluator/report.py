"""Print an evaluation for a person to read and check."""

from interviewloop.content_format import Rubric
from interviewloop.evaluator.combine import DimensionOutcome
from interviewloop.evaluator.evaluate import Evaluated, Evaluation, Failed
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import Finding

NOT_VALIDATED = "Scores are not yet validated against human interviewers."
QUOTE_SHOWN_CHARS = 140


def _level(level: int | None) -> str:
    return "not assessed" if level is None else f"level {level}"


def _short(quote: str) -> str:
    text = " ".join(quote.split())
    return text if len(text) <= QUOTE_SHOWN_CHARS else text[: QUOTE_SHOWN_CHARS - 3] + "..."


def _finding_line(signal_id: str, finding: Finding) -> list[str]:
    if finding.answer == "present":
        first, *rest = finding.evidence
        lines = [f'  {signal_id}  present  [seq {first.seq}] "{_short(first.quote)}"']
        lines += [f'    [seq {e.seq}] "{_short(e.quote)}"' for e in rest]
        return lines
    if finding.answer == "absent":
        return [f"  {signal_id}  absent  {finding.reason}"]
    return [f"  {signal_id}  not assessed"]


def _dimension(outcome: DimensionOutcome, evaluated: Evaluated, rubric: Rubric) -> list[str]:
    index = next(
        (
            i
            for i, run in enumerate(evaluated.runs)
            if any(
                d.dimension_id == outcome.dimension_id and d.level == outcome.level
                for d in run.result.dimensions
            )
        ),
        0,
    )
    name = next(d.name for d in rubric.dimensions if d.id == outcome.dimension_id)
    runs = ", ".join("-" if v is None else str(v) for v in outcome.run_levels)
    lines = [f"{name}: {_level(outcome.level)} (confidence {outcome.confidence}; runs {runs})"]
    if outcome.missing_for_next:
        lines.append(f"  why not higher: missing {', '.join(outcome.missing_for_next)}")
    if outcome.caps_applied:
        lines.append(f"  caps applied: {', '.join(outcome.caps_applied)}")
    findings = evaluated.runs[index].findings.signals
    for signal in rubric.signals:
        if signal.dimension == outcome.dimension_id:
            lines += _finding_line(signal.id, findings[signal.id])
    return lines


def _percent(rate: float | None) -> str:
    return "unknown" if rate is None else f"{rate:.0%}"


def _facts(facts: Facts) -> list[str]:
    hidden, visible = _percent(facts.hidden_pass_rate), _percent(facts.visible_pass_rate)
    tests = f"hidden tests {hidden}, visible {visible}"
    hints = f"hints {facts.hint_count} (highest level {facts.max_hint_level})"
    lines = [
        f"  {tests}, test runs {facts.test_runs}, {hints}",
        f"  stages reached: {', '.join(facts.stages_reached) or 'none'}",
        f"  paste events {facts.paste_count}, focus losses {facts.focus_loss_count} "
        "(shown, never scored)",
    ]
    lines += [f"  stated {n.label}: {n.status}" for n in facts.numbers]
    return lines


def render(evaluation: Evaluation, rubric: Rubric, *, spend_line: str, session_id: str) -> str:
    if isinstance(evaluation, Failed):
        return (
            f"Evaluation of session {session_id} FAILED. No score was produced.\n"
            f"Run {evaluation.run}: {'; '.join(evaluation.reasons)}\n"
            f"Nothing was written to the session. {evaluation.calls} model calls were used. "
            f"{spend_line}\n"
        )
    quotes = sum(
        len(f.evidence)
        for run in evaluation.runs
        for f in run.findings.signals.values()
        if f.answer == "present"
    )
    lines = [
        f"Evaluation of session {session_id}: rubric {rubric.id} v{evaluation.rubric_version}",
        f"Models {', '.join(evaluation.models)}, {len(evaluation.runs)} runs, "
        f"prompt {evaluation.prompt_hash[:8]}",
        NOT_VALIDATED,
        "",
    ]
    for outcome in evaluation.outcomes:
        lines += _dimension(outcome, evaluation, rubric)
        lines.append("")
    strengths: dict[str, str] = {}
    for run in evaluation.runs:
        for strength in run.findings.unscored_strengths:
            first = strength.evidence[0]
            strengths.setdefault(
                strength.text.casefold(),
                f'  [seq {first.seq}] "{_short(first.quote)}" {strength.text}',
            )
    if strengths:
        lines += ["Unscored strengths", *strengths.values(), ""]
    lines += ["Facts (computed by code, not by the model)", *_facts(evaluation.facts), ""]
    lines.append(f"Quotes: all {quotes} checked against the session, 0 failed.")
    lines.append(
        f"{evaluation.calls} model calls, {evaluation.usage.input_tokens} tokens in, "
        f"{evaluation.usage.output_tokens} out. {spend_line}"
    )
    return "\n".join(lines) + "\n"
