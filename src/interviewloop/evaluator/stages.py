"""A signal tied to a stage the interview never reached is not assessed. Code decides this."""

from interviewloop.content_format import Rubric
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import Finding, NotAssessed, RunFindings


def unreached_signals(rubric: Rubric, facts: Facts) -> tuple[str, ...]:
    reached = set(facts.stages_reached)
    return tuple(s.id for s in rubric.signals if s.stage is not None and s.stage not in reached)


def apply_stage_rule(findings: RunFindings, rubric: Rubric, facts: Facts) -> RunFindings:
    """Replace the model's answer for every signal in an unreached stage."""
    skipped = unreached_signals(rubric, facts)
    if not skipped:
        return findings
    answers: dict[str, Finding] = dict(findings.signals)
    for signal_id in skipped:
        if signal_id in answers:
            answers[signal_id] = NotAssessed(answer="not_assessed")
    return findings.model_copy(update={"signals": answers})
