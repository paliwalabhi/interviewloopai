"""The file a tester sends the owner: feedback, disputes, problem ids and levels.

It never holds a key or a setting. What the candidate said is in it only when asked for.
"""

from collections.abc import Iterable
from datetime import datetime

from interviewloop.api.models import (
    ExportDispute,
    ExportOut,
    ExportSession,
    ExportTurn,
    FeedbackOut,
)
from interviewloop.evaluator.evaluate import Evaluated, QuestionsEvaluated
from interviewloop.evaluator.store import EvaluationStore
from interviewloop.events import Event, SessionEnded, SessionId, SessionMeta, Turn
from interviewloop.events.corrections import apply_corrections

EXPORT_FILENAME = "interviewloop-export.json"


def _session(
    sid: SessionId,
    meta: SessionMeta,
    events: list[Event],
    evaluations: EvaluationStore | None,
    transcripts: bool,
) -> ExportSession:
    latest = None if evaluations is None else evaluations.latest(sid)
    levels: dict[str, int | None] = {}
    if latest is not None and isinstance(latest.evaluation, Evaluated):
        levels = {o.dimension_id: o.level for o in latest.evaluation.outcomes}
    elif latest is not None and isinstance(latest.evaluation, QuestionsEvaluated):
        levels = {
            f"{q.problem_id}/{o.dimension_id}": o.level
            for q in latest.evaluation.questions
            if q.evaluation is not None
            for o in q.evaluation.outcomes
        }
    transcript = None
    if transcripts:
        transcript = [
            ExportTurn(seq=e.seq, speaker=e.event.speaker, text=e.event.text)
            for e in apply_corrections(events)
            if isinstance(e.event, Turn)
        ]
    return ExportSession(
        session_id=sid,
        problem_id=meta.problem_id,
        started_at=meta.started_at,
        mode=meta.mode,
        job_level=meta.job_level,
        retry_of=meta.retry_of,
        ended=any(isinstance(e.event, SessionEnded) for e in events),
        evaluation=None if latest is None else latest.evaluation.status,
        levels=levels,
        disputes=[]
        if evaluations is None
        else [
            ExportDispute(
                dimension_id=d.dimension_id, reason=d.reason, created_at_ms=d.created_at_ms
            )
            for d in evaluations.disputes(sid)
        ],
        feedback=[]
        if evaluations is None
        else [
            FeedbackOut(id=f.id, rating=f.rating, text=f.text, created_at_ms=f.created_at_ms)
            for f in evaluations.feedback(sid)
        ],
        transcript=transcript,
        problem_ids=list(meta.problem_ids or ()),
    )


def build_export(
    sessions: Iterable[tuple[SessionId, SessionMeta, list[Event]]],
    evaluations: EvaluationStore | None,
    *,
    transcripts: bool,
    exported_at: datetime,
) -> ExportOut:
    return ExportOut(
        exported_at=exported_at,
        transcripts_included=transcripts,
        sessions=[_session(sid, m, ev, evaluations, transcripts) for sid, m, ev in sessions],
    )
