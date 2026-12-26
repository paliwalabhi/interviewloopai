"""Turn a stored evaluation into the scorecard the browser shows. Nothing here sets a level."""

from collections.abc import Mapping

from interviewloop.api.models import (
    DimensionScore,
    EvidenceOut,
    HiddenNotCounted,
    HiddenRan,
    HiddenTests,
    IntegrityOut,
    MissingSignal,
    OverallScore,
    QuestionScore,
    RedirectOut,
    Scorecard,
    ScorecardFailed,
    SignalOut,
    StrengthOut,
)
from interviewloop.content_format import Rubric
from interviewloop.evaluator.evaluate import (
    Evaluated,
    KeptRubric,
    QuestionsEvaluated,
    keep_rubric,
)
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import Evidence, Finding
from interviewloop.evaluator.levels import overall_level, overall_level_of_questions
from interviewloop.evaluator.report import NOT_VALIDATED
from interviewloop.evaluator.store import StoredEvaluation
from interviewloop.events import Event, Probe, TestRun, Turn
from interviewloop.session import REDIRECT_TOPIC, split_questions


def corrected_seqs(events: list[Event]) -> frozenset[int]:
    """The seqs of candidate turns whose words a later correction replaced."""
    return frozenset(
        e.event.corrects
        for e in events
        if isinstance(e.event, Turn) and e.event.corrects is not None
    )


def redirects(events: list[Event]) -> list[RedirectOut]:
    return [
        RedirectOut(seq=e.seq, text=e.event.text)
        for e in events
        if isinstance(e.event, Probe) and e.event.topic == REDIRECT_TOPIC
    ]


def _evidence(items: tuple[Evidence, ...], corrected: frozenset[int]) -> list[EvidenceOut]:
    return [EvidenceOut(seq=e.seq, quote=e.quote, corrected=e.seq in corrected) for e in items]


def _signal(
    signal_id: str, question: str, finding: Finding, corrected: frozenset[int]
) -> SignalOut:
    if finding.answer == "present":
        return SignalOut(
            id=signal_id,
            question=question,
            answer="present",
            evidence=_evidence(finding.evidence, corrected),
            reason="",
        )
    reason = finding.reason if finding.answer == "absent" else ""
    return SignalOut(
        id=signal_id, question=question, answer=finding.answer, evidence=[], reason=reason
    )


def _wording(evaluated: Evaluated, installed: Rubric) -> tuple[KeptRubric, str | None]:
    """The rubric to show the evaluation with, and its version when that is not the version the
    evaluation was scored with. Only an evaluation stored without its rubric uses the installed
    one."""
    if evaluated.rubric is not None:
        return evaluated.rubric, None
    other = None if installed.version == evaluated.rubric_version else installed.version
    return keep_rubric(installed), other


def _dimension(
    evaluated: Evaluated, rubric: KeptRubric, index: int, corrected: frozenset[int]
) -> DimensionScore:
    outcome = evaluated.outcomes[index]
    # Show the evidence of a run that reached the level the three runs settled on.
    run = next(
        (r for r in evaluated.runs if r.result.dimensions[index].level == outcome.level),
        evaluated.runs[0],
    )
    # The installed rubric may have lost or gained parts since an evaluation that kept no copy. A
    # part it lost shows its id, and a signal the evaluation never asked about is left out.
    names = {d.id: d.name for d in rubric.dimensions}
    questions = {s.id: s.question for s in rubric.signals}
    return DimensionScore(
        id=outcome.dimension_id,
        name=names.get(outcome.dimension_id, outcome.dimension_id),
        level=outcome.level,
        confidence=outcome.confidence,
        run_levels=list(outcome.run_levels),
        why_not_higher=[
            MissingSignal(id=sid, question=questions.get(sid, sid))
            for sid in outcome.missing_for_next
        ],
        caps_applied=list(outcome.caps_applied),
        signals=[
            _signal(s.id, s.question, run.findings.signals[s.id], corrected)
            for s in rubric.signals
            if s.dimension == outcome.dimension_id and s.id in run.findings.signals
        ],
    )


def _strengths(evaluated: Evaluated, corrected: frozenset[int]) -> list[StrengthOut]:
    seen: dict[str, StrengthOut] = {}
    for run in evaluated.runs:
        for strength in run.findings.unscored_strengths:
            seen.setdefault(
                strength.text.casefold(),
                StrengthOut(text=strength.text, evidence=_evidence(strength.evidence, corrected)),
            )
    return list(seen.values())


def _hidden_tests(events: list[Event], facts: Facts, rubric: KeptRubric) -> HiddenTests:
    """What the scoring saw of the hidden tests, from the same run its pass rate came from."""
    if not rubric.hidden_test_cap:
        return HiddenNotCounted(status="not_used")
    # A run can arrive after the scoring gave up waiting for it. The log only appends, so the
    # runs the scoring saw are the first `facts.test_runs` of them.
    seen = [e.event for e in events if isinstance(e.event, TestRun)][: facts.test_runs]
    final = [r for r in seen if r.suite == "hidden" and r.code_seq == facts.final_code_seq]
    if not final:
        return HiddenNotCounted(status="not_run")
    run = final[-1]
    if run.outcome != "ran":
        return HiddenNotCounted(status=run.outcome)
    if run.passed + run.failed == 0:  # a load error saved before runs had an outcome
        return HiddenNotCounted(status="not_run")
    return HiddenRan(passed=run.passed, failed=run.failed)


def _overall(levels: list[int | None]) -> OverallScore:
    return OverallScore(
        level=overall_level(levels),
        areas_reached=sum(level is not None for level in levels),
        areas=len(levels),
    )


def build_scorecard(
    stored: StoredEvaluation,
    rubric: Rubric | Mapping[str, Rubric],
    events: list[Event] | None = None,
    titles: Mapping[str, str] | None = None,
) -> Scorecard | ScorecardFailed:
    """``rubric`` is the one installed now, used only by an evaluation that kept no copy of its
    own. ``events`` is the session's log, for the corrected turns and the redirects. For a session
    with several questions, ``rubric`` maps each question's problem id to its rubric and
    ``titles`` to its title."""
    log = events or []
    corrected = corrected_seqs(log)
    evaluation = stored.evaluation
    if isinstance(evaluation, QuestionsEvaluated):
        rubrics = rubric if isinstance(rubric, Mapping) else {}
        return _questions_scorecard(stored, evaluation, rubrics, titles or {}, log, corrected)
    if not isinstance(evaluation, Evaluated):
        return ScorecardFailed(
            evaluation_id=stored.id,
            created_at_ms=stored.created_at_ms,
            label=NOT_VALIDATED,
            reasons=list(evaluation.reasons),
        )
    if isinstance(rubric, Mapping):
        raise TypeError("a session with one question is scored with one rubric")
    kept, wording_from = _wording(evaluation, rubric)
    levels = [o.level for o in evaluation.outcomes]
    return Scorecard(
        overall=_overall(levels),
        evaluation_id=stored.id,
        created_at_ms=stored.created_at_ms,
        models=list(evaluation.models),
        rubric_id=kept.id,
        rubric_version=evaluation.rubric_version,
        wording_from_version=wording_from,
        label=NOT_VALIDATED,
        dimensions=[
            _dimension(evaluation, kept, i, corrected) for i in range(len(evaluation.outcomes))
        ],
        unscored_strengths=_strengths(evaluation, corrected),
        integrity=IntegrityOut(
            paste_count=evaluation.facts.paste_count,
            focus_loss_count=evaluation.facts.focus_loss_count,
        ),
        redirects=redirects(log),
        hidden_tests=_hidden_tests(log, evaluation.facts, kept),
    )


def _questions_scorecard(
    stored: StoredEvaluation,
    evaluation: QuestionsEvaluated,
    rubrics: Mapping[str, Rubric],
    titles: Mapping[str, str],
    log: list[Event],
    corrected: frozenset[int],
) -> Scorecard:
    questions: list[QuestionScore] = []
    question_levels: list[list[int | None] | None] = []
    areas = reached = paste = focus = 0
    started = split_questions(log, [q.problem_id for q in evaluation.questions])
    for item in evaluation.questions:
        title = titles.get(item.problem_id, item.problem_id)
        done = item.evaluation
        if done is None:
            # Never reached: no rubric is shown, and it counts as level 1 in the overall level.
            question_levels.append(None)
            questions.append(
                QuestionScore(
                    index=item.index,
                    problem_id=item.problem_id,
                    title=title,
                    reached=False,
                    rubric_id=None,
                    rubric_version=None,
                    overall=OverallScore(level=None, areas_reached=0, areas=0),
                    dimensions=[],
                    unscored_strengths=[],
                )
            )
            continue
        kept, wording_from = _wording(done, rubrics[item.problem_id])
        levels = [o.level for o in done.outcomes]
        question_levels.append(levels)
        areas += len(levels)
        reached += sum(level is not None for level in levels)
        paste += done.facts.paste_count
        focus += done.facts.focus_loss_count
        questions.append(
            QuestionScore(
                index=item.index,
                problem_id=item.problem_id,
                title=title,
                reached=True,
                rubric_id=kept.id,
                rubric_version=done.rubric_version,
                wording_from_version=wording_from,
                overall=_overall(levels),
                dimensions=[
                    _dimension(done, kept, i, corrected) for i in range(len(done.outcomes))
                ],
                unscored_strengths=_strengths(done, corrected),
                hidden_tests=_hidden_tests(started[item.index].events, done.facts, kept),
            )
        )
    return Scorecard(
        overall=OverallScore(
            level=overall_level_of_questions(question_levels), areas_reached=reached, areas=areas
        ),
        evaluation_id=stored.id,
        created_at_ms=stored.created_at_ms,
        models=list(evaluation.models),
        rubric_id="",
        rubric_version="",
        label=NOT_VALIDATED,
        dimensions=[],
        unscored_strengths=[],
        integrity=IntegrityOut(paste_count=paste, focus_loss_count=focus),
        redirects=redirects(log),
        questions=questions,
    )
