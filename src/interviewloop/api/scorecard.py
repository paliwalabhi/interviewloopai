"""Turn a stored evaluation into the scorecard the browser shows. Nothing here sets a level."""

from interviewloop.api.models import (
    DimensionScore,
    EvidenceOut,
    IntegrityOut,
    MissingSignal,
    Scorecard,
    ScorecardFailed,
    SignalOut,
    StrengthOut,
)
from interviewloop.content_format import Rubric
from interviewloop.evaluator.evaluate import Evaluated
from interviewloop.evaluator.findings import Evidence, Finding
from interviewloop.evaluator.report import NOT_VALIDATED
from interviewloop.evaluator.store import StoredEvaluation


def _evidence(items: tuple[Evidence, ...]) -> list[EvidenceOut]:
    return [EvidenceOut(seq=e.seq, quote=e.quote) for e in items]


def _signal(signal_id: str, question: str, finding: Finding) -> SignalOut:
    if finding.answer == "present":
        return SignalOut(
            id=signal_id,
            question=question,
            answer="present",
            evidence=_evidence(finding.evidence),
            reason="",
        )
    reason = finding.reason if finding.answer == "absent" else ""
    return SignalOut(
        id=signal_id, question=question, answer=finding.answer, evidence=[], reason=reason
    )


def _dimension(evaluated: Evaluated, rubric: Rubric, index: int) -> DimensionScore:
    outcome = evaluated.outcomes[index]
    # Show the evidence of a run that reached the level the three runs settled on.
    run = next(
        (r for r in evaluated.runs if r.result.dimensions[index].level == outcome.level),
        evaluated.runs[0],
    )
    questions = {s.id: s.question for s in rubric.signals}
    dimension = next(d for d in rubric.dimensions if d.id == outcome.dimension_id)
    return DimensionScore(
        id=dimension.id,
        name=dimension.name,
        level=outcome.level,
        confidence=outcome.confidence,
        run_levels=list(outcome.run_levels),
        why_not_higher=[
            MissingSignal(id=sid, question=questions[sid]) for sid in outcome.missing_for_next
        ],
        caps_applied=list(outcome.caps_applied),
        signals=[
            _signal(s.id, s.question, run.findings.signals[s.id])
            for s in rubric.signals
            if s.dimension == dimension.id
        ],
    )


def _strengths(evaluated: Evaluated) -> list[StrengthOut]:
    seen: dict[str, StrengthOut] = {}
    for run in evaluated.runs:
        for strength in run.findings.unscored_strengths:
            seen.setdefault(
                strength.text.casefold(),
                StrengthOut(text=strength.text, evidence=_evidence(strength.evidence)),
            )
    return list(seen.values())


def build_scorecard(stored: StoredEvaluation, rubric: Rubric) -> Scorecard | ScorecardFailed:
    evaluation = stored.evaluation
    if not isinstance(evaluation, Evaluated):
        return ScorecardFailed(
            evaluation_id=stored.id,
            created_at_ms=stored.created_at_ms,
            label=NOT_VALIDATED,
            reasons=list(evaluation.reasons),
        )
    return Scorecard(
        evaluation_id=stored.id,
        created_at_ms=stored.created_at_ms,
        models=list(evaluation.models),
        rubric_id=rubric.id,
        rubric_version=evaluation.rubric_version,
        label=NOT_VALIDATED,
        dimensions=[_dimension(evaluation, rubric, i) for i in range(len(evaluation.outcomes))],
        unscored_strengths=_strengths(evaluation),
        integrity=IntegrityOut(
            paste_count=evaluation.facts.paste_count,
            focus_loss_count=evaluation.facts.focus_loss_count,
        ),
    )
