"""The routes. They parse the request, call the session service and shape the response."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse

from interviewloop.api import voice
from interviewloop.api.errors import (
    EvaluationNotReadyError,
    EvaluationRunningError,
    NoTestsError,
    ScoringUnavailableError,
    describe,
)
from interviewloop.api.export import EXPORT_FILENAME, build_export
from interviewloop.api.models import (
    Accepted,
    AdvanceIn,
    CodeIn,
    CorrectionIn,
    CreateSession,
    Delta,
    DiagramIn,
    DisputeIn,
    DisputeOut,
    Done,
    ErrorFrame,
    EvaluationOut,
    EventList,
    ExportOut,
    FeedbackIn,
    FeedbackOut,
    Frame,
    Health,
    HintGiven,
    HintOffered,
    IntegrityIn,
    InterviewerSaid,
    NudgeOut,
    ProblemList,
    ProblemOut,
    RescoreIn,
    RoleList,
    RoleOut,
    Scorecard,
    ScorecardFailed,
    SessionList,
    SessionOut,
    SessionSummary,
    StateOut,
    TestSuiteOut,
    TurnIn,
    Withheld,
)
from interviewloop.api.parts import AppParts
from interviewloop.api.scorecard import build_scorecard
from interviewloop.content_format import JobLevel, Problem
from interviewloop.events import Event, SessionId
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.apply import apply_part
from interviewloop.interviewer.numbers import record_stated_numbers
from interviewloop.models.base import parse_spec
from interviewloop.session import (
    ActionRefused,
    BrowserTestRun,
    HiddenTestsLockedError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")
router.include_router(voice.router)


def _parts(request: Request) -> AppParts:
    parts: AppParts = request.app.state.parts
    return parts


def _state(parts: AppParts, sid: SessionId) -> StateOut:
    state = parts.service.state(sid)
    return StateOut.of(state, parts.service.elapsed_ms(sid))


def _load_for_scoring(parts: AppParts, sid: SessionId) -> tuple[list[Event], Problem]:
    events = parts.service.events(sid)
    return events, parts.problems[parts.service.meta(sid).problem_id]


async def _start_scoring(
    parts: AppParts, sid: SessionId, spec: str | None, *, first_only: bool
) -> bool:
    scoring = parts.scoring
    if scoring is None:
        raise ScoringUnavailableError
    events, problem = await run_in_threadpool(_load_for_scoring, parts, sid)
    return scoring.start(
        sid,
        spec or scoring.default_model,
        events,
        problem,
        job_level=parts.service.meta(sid).job_level,
        only_if_none_stored=first_only,
        # The first evaluation may start before the browser has run the hidden tests.
        reload=(lambda: parts.service.events(sid)) if first_only else None,
    )


async def _state_after(parts: AppParts, sid: SessionId) -> StateOut:
    """The state, and the first evaluation of the session if it has just ended."""
    state = await run_in_threadpool(_state, parts, sid)
    if state.ended and parts.scoring is not None:
        await _start_scoring(parts, sid, None, first_only=True)
    return state


def _sse(frame: Frame) -> str:
    return f"event: {frame.type}\ndata: {frame.model_dump_json()}\n\n"


@router.get("/health")
def health() -> Health:
    return Health()


@router.get("/problems")
def list_problems(request: Request) -> ProblemList:
    parts = _parts(request)
    return ProblemList(
        problems=[ProblemOut.of(p, parts.files.get(p.id)) for p in parts.problems.values()]
    )


@router.get("/roles")
def list_roles(request: Request) -> RoleList:
    return RoleList(roles=[RoleOut.of(r) for r in _parts(request).roles.values()])


@router.post("/sessions", status_code=201)
def create_session(body: CreateSession, request: Request) -> SessionOut:
    parts = _parts(request)
    if body.problem_id in parts.problems:
        offered = _levels_offered(parts, body.problem_id)
        if body.job_level not in offered:
            raise ActionRefused(
                f"The role of this problem offers {', '.join(offered)}, not {body.job_level}."
            )
    sid = parts.service.start(body.problem_id, mode=body.mode, job_level=body.job_level)
    return SessionOut(
        session_id=sid,
        problem=ProblemOut.of(parts.problems[body.problem_id], parts.files.get(body.problem_id)),
        state=_state(parts, sid),
        mode=body.mode,
        job_level=body.job_level,
    )


def _levels_offered(parts: AppParts, problem_id: str) -> tuple[JobLevel, ...]:
    """The levels of the problem's role. A server with no roles, as in some tests, has senior."""
    for role in parts.roles.values():
        if any(r.problem == problem_id for r in role.rounds):
            return role.levels
    return ("senior",)


HISTORY_PAGE = 50
HISTORY_MAX = 200


def _evaluation_status(
    parts: AppParts, sid: SessionId
) -> Literal["not_started", "running", "evaluated", "failed"] | None:
    scoring = parts.scoring
    if scoring is None:
        return None
    if scoring.is_running(sid):
        return "running"
    latest = scoring.store.latest(sid)
    return "not_started" if latest is None else latest.evaluation.status


def _history(parts: AppParts, offset: int, limit: int) -> SessionList:
    # One more than the page, to know whether another page follows.
    records = parts.service.history(limit + 1, offset)
    page = records[:limit]
    return SessionList(
        sessions=[
            SessionSummary(
                session_id=r.session_id,
                problem_id=r.meta.problem_id,
                problem_title=parts.problems[r.meta.problem_id].title,
                started_at=r.meta.started_at,
                mode=r.meta.mode,
                ended=r.state.ended,
                evaluation=_evaluation_status(parts, r.session_id),
                replay_seq=r.replay_seq,
                retry_of=r.meta.retry_of,
                job_level=r.meta.job_level,
            )
            for r in page
        ],
        next_offset=offset + limit if len(records) > limit else None,
    )


@router.get("/sessions")
async def list_sessions(
    request: Request,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=HISTORY_MAX)] = HISTORY_PAGE,
) -> SessionList:
    """Every past interview, newest first, a page at a time."""
    return await run_in_threadpool(_history, _parts(request), offset, limit)


@router.get("/sessions/{session_id}")
def get_session(session_id: str, request: Request) -> SessionOut:
    parts = _parts(request)
    sid = SessionId(session_id)
    state = _state(parts, sid)
    meta = parts.service.meta(sid)
    problem = parts.problems[meta.problem_id]
    return SessionOut(
        session_id=sid,
        problem=ProblemOut.of(problem, parts.files.get(problem.id)),
        state=state,
        mode=meta.mode,
        job_level=meta.job_level,
    )


@router.post("/sessions/{session_id}/retry", status_code=201)
def post_retry(session_id: str, request: Request) -> SessionOut:
    """Try again: a new session of the same problem and mode."""
    parts = _parts(request)
    sid = parts.service.retry(SessionId(session_id))
    problem = parts.problems[parts.service.meta(sid).problem_id]
    return SessionOut(
        session_id=sid,
        problem=ProblemOut.of(problem, parts.files.get(problem.id)),
        state=_state(parts, sid),
        mode=parts.service.meta(sid).mode,
        job_level=parts.service.meta(sid).job_level,
    )


def _feedback(parts: AppParts, sid: SessionId, body: FeedbackIn) -> FeedbackOut:
    scoring = parts.scoring
    if scoring is None:
        raise ScoringUnavailableError
    parts.service.meta(sid)  # an unknown session is a 404
    stored = scoring.store.add_feedback(sid, body.rating, body.text.strip(), scoring.now_ms())
    logger.info("feedback saved session_id=%s rating=%d", sid, body.rating)
    return FeedbackOut(
        id=stored.id, rating=stored.rating, text=stored.text, created_at_ms=stored.created_at_ms
    )


@router.post("/sessions/{session_id}/feedback", status_code=201)
async def post_feedback(session_id: str, body: FeedbackIn, request: Request) -> FeedbackOut:
    return await run_in_threadpool(_feedback, _parts(request), SessionId(session_id), body)


def _export(parts: AppParts, transcripts: bool) -> ExportOut:
    store = None if parts.scoring is None else parts.scoring.store
    now_ms = parts.scoring.now_ms() if parts.scoring is not None else int(time.time() * 1000)
    return build_export(
        parts.service.logged(),
        store,
        transcripts=transcripts,
        exported_at=datetime.fromtimestamp(now_ms / 1000, tz=UTC),
    )


@router.get("/export")
async def get_export(request: Request, transcripts: bool = False) -> Response:
    """Feedback, disputes, problem ids and levels, as a file to send the owner."""
    out = await run_in_threadpool(_export, _parts(request), transcripts)
    return Response(
        content=out.model_dump_json(indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{EXPORT_FILENAME}"'},
    )


@router.get("/sessions/{session_id}/state")
async def get_state(session_id: str, request: Request) -> StateOut:
    return await _state_after(_parts(request), SessionId(session_id))


@router.get("/sessions/{session_id}/events")
def get_events(
    session_id: str, request: Request, after: Annotated[int, Query(ge=0)] = 0
) -> EventList:
    return EventList(events=_parts(request).service.events(SessionId(session_id), after))


@router.post("/sessions/{session_id}/code", status_code=201)
def post_code(session_id: str, body: CodeIn, request: Request) -> Event:
    return _parts(request).service.code_snapshot(SessionId(session_id), body.code, body.language)


@router.post("/sessions/{session_id}/corrections", status_code=201)
def post_correction(session_id: str, body: CorrectionIn, request: Request) -> Event:
    return _parts(request).service.correct(SessionId(session_id), body.seq, body.text)


@router.post("/sessions/{session_id}/test-runs", status_code=201)
def post_test_run(session_id: str, body: BrowserTestRun, request: Request) -> Event:
    return _parts(request).service.test_run(SessionId(session_id), body)


@router.post("/sessions/{session_id}/diagram", status_code=201)
def post_diagram(session_id: str, body: DiagramIn, request: Request) -> Event:
    return _parts(request).service.diagram(SessionId(session_id), body.scene)


@router.post("/sessions/{session_id}/integrity", status_code=201)
def post_integrity(session_id: str, body: IntegrityIn, request: Request) -> Event:
    return _parts(request).service.integrity(
        SessionId(session_id), body.signal, body.chars, body.duration_ms
    )


@router.post("/sessions/{session_id}/advance")
async def post_advance(session_id: str, body: AdvanceIn, request: Request) -> StateOut:
    parts = _parts(request)
    sid = SessionId(session_id)
    await run_in_threadpool(parts.service.advance, sid, body.from_stage)
    return await _state_after(parts, sid)


@router.post("/sessions/{session_id}/end")
async def post_end(session_id: str, request: Request) -> StateOut:
    parts = _parts(request)
    sid = SessionId(session_id)
    if parts.voice is not None:
        await parts.voice.hub.flush(sid)  # words heard and not yet written go in first
    await run_in_threadpool(parts.service.end, sid)
    return await _state_after(parts, sid)


@router.post("/sessions/{session_id}/nudge")
async def post_nudge(session_id: str, request: Request) -> NudgeOut:
    """Ask the interviewer whether the candidate's quiet time calls for a hint offer."""
    parts = _parts(request)
    sid = SessionId(session_id)
    state = await run_in_threadpool(parts.service.state, sid)
    offer: Event | None = None
    if not state.ended:
        meta = await run_in_threadpool(parts.service.meta, sid)
        ctx = iv.TurnContext(
            session_id=sid,
            problem=parts.problems[meta.problem_id],
            events=await run_in_threadpool(parts.service.events, sid),
            state=state,
            mode=parts.reply_mode,
            elapsed_ms=await run_in_threadpool(parts.service.elapsed_ms, sid),
        )
        async for part in parts.interviewer.nudge(ctx):
            applied = await run_in_threadpool(apply_part, parts.service, sid, part)
            if applied is not None and applied.kind == "hint_offered":
                offer = applied.event
    return NudgeOut(offer=offer, state=await _state_after(parts, sid))


def _evaluation_out(parts: AppParts, sid: SessionId) -> EvaluationOut:
    scoring = parts.scoring
    if scoring is None:
        raise ScoringUnavailableError
    parts.service.meta(sid)  # an unknown session is a 404
    # Whether a job runs is read first. A job stores its result before it stops, so one that
    # ends after this read is found by the store reads below, and never reads as not started.
    running = scoring.is_running(sid)
    latest = scoring.store.latest(sid)
    attempts = scoring.store.count(sid)
    if running:
        status: Literal["not_started", "running", "evaluated", "failed"] = "running"
    elif latest is None:
        status = "not_started"
    else:
        status = latest.evaluation.status
    models = (
        list(latest.evaluation.models) if latest and latest.evaluation.status == "evaluated" else []
    )
    return EvaluationOut(
        status=status,
        evaluation_id=None if latest is None else latest.id,
        models=models,
        created_at_ms=None if latest is None else latest.created_at_ms,
        attempts=attempts,
    )


@router.get("/sessions/{session_id}/evaluation")
async def get_evaluation(session_id: str, request: Request) -> EvaluationOut:
    return await run_in_threadpool(_evaluation_out, _parts(request), SessionId(session_id))


def _scorecard(
    parts: AppParts, sid: SessionId, evaluation_id: int | None
) -> Scorecard | ScorecardFailed:
    scoring = parts.scoring
    if scoring is None:
        raise ScoringUnavailableError
    meta = parts.service.meta(sid)
    stored = (
        scoring.store.latest(sid)
        if evaluation_id is None
        else scoring.store.get(sid, evaluation_id)
    )
    if stored is None:
        raise EvaluationNotReadyError
    rubric = scoring.rubric(meta.problem_id, meta.job_level)
    return build_scorecard(stored, rubric, parts.service.events(sid))


@router.get("/sessions/{session_id}/scorecard")
async def get_scorecard(
    session_id: str, request: Request, evaluation_id: Annotated[int | None, Query(ge=1)] = None
) -> Scorecard | ScorecardFailed:
    return await run_in_threadpool(
        _scorecard, _parts(request), SessionId(session_id), evaluation_id
    )


@router.post("/sessions/{session_id}/rescore", status_code=202)
async def post_rescore(session_id: str, body: RescoreIn, request: Request) -> EvaluationOut:
    parts = _parts(request)
    sid = SessionId(session_id)
    if parts.scoring is None:
        raise ScoringUnavailableError
    if body.model is not None:
        try:
            parse_spec(body.model)
        except ValueError:
            raise ActionRefused("The model must look like provider:model.") from None
    state = await run_in_threadpool(parts.service.state, sid)
    if not state.ended:
        raise ActionRefused("The interview has not ended, so there is nothing to score.")
    if not await _start_scoring(parts, sid, body.model, first_only=False):
        raise EvaluationRunningError
    out = await run_in_threadpool(_evaluation_out, parts, sid)
    # The job may already be done by now. The answer says it was started.
    return out.model_copy(update={"status": "running"})


def _dispute(parts: AppParts, sid: SessionId, body: DisputeIn) -> DisputeOut:
    scoring = parts.scoring
    if scoring is None:
        raise ScoringUnavailableError
    meta = parts.service.meta(sid)
    rubric = scoring.rubric(meta.problem_id, meta.job_level)
    latest = scoring.store.latest(sid)
    if latest is None:
        raise EvaluationNotReadyError
    if body.dimension_id is not None and body.dimension_id not in {d.id for d in rubric.dimensions}:
        raise ActionRefused("That dimension is not in the rubric.")
    if not body.reason.strip():
        raise ActionRefused("Say why the score is wrong.")
    stored = scoring.store.add_dispute(
        sid, latest.id, body.dimension_id, body.reason, scoring.now_ms()
    )
    logger.info("score disputed session_id=%s evaluation_id=%d", sid, latest.id)
    return DisputeOut(
        id=stored.id,
        evaluation_id=stored.evaluation_id,
        dimension_id=stored.dimension_id,
        reason=stored.reason,
        created_at_ms=stored.created_at_ms,
    )


@router.post("/sessions/{session_id}/score-disputes", status_code=201)
async def post_score_dispute(session_id: str, body: DisputeIn, request: Request) -> DisputeOut:
    return await run_in_threadpool(_dispute, _parts(request), SessionId(session_id), body)


@router.get("/sessions/{session_id}/visible-tests")
def get_visible_tests(session_id: str, request: Request) -> TestSuiteOut:
    parts = _parts(request)
    problem_id = parts.service.meta(SessionId(session_id)).problem_id
    files = parts.files.get(problem_id)
    if files is None or files.visible_tests is None:
        raise NoTestsError
    return TestSuiteOut(suite="visible", language="python", source=files.visible_tests)


@router.get("/sessions/{session_id}/hidden-tests")
def get_hidden_tests(session_id: str, request: Request) -> TestSuiteOut:
    """The hidden tests, once the session has left its `hidden_tests_stage` or ended after
    entering it. Reading them writes nothing."""
    parts = _parts(request)
    sid = SessionId(session_id)
    files = parts.files.get(parts.service.meta(sid).problem_id)
    if files is None or files.hidden_tests is None:
        raise NoTestsError
    if not parts.service.state(sid).hidden_tests_released:
        raise HiddenTestsLockedError("The hidden tests open after the test stage ends.")
    return TestSuiteOut(suite="hidden", language="python", source=files.hidden_tests)


@router.post(
    "/sessions/{session_id}/turn",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Frames, see api.md"}},
)
async def post_turn(session_id: str, body: TurnIn, request: Request) -> StreamingResponse:
    parts = _parts(request)
    sid = SessionId(session_id)
    # Record the turn before streaming, so a refusal is an ordinary HTTP error.
    accepted = await run_in_threadpool(parts.service.candidate_turn, sid, body.text)
    return StreamingResponse(
        _reply_stream(parts, sid, accepted, body.text),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


async def _reply_stream(
    parts: AppParts, sid: SessionId, accepted: Event, text: str
) -> AsyncIterator[str]:
    yield _sse(Accepted(event=accepted))
    numbers = _start_numbers(parts, sid, text)
    try:
        state = await run_in_threadpool(parts.service.state, sid)
        events = await run_in_threadpool(parts.service.events, sid)
        meta = await run_in_threadpool(parts.service.meta, sid)
        elapsed = await run_in_threadpool(parts.service.elapsed_ms, sid)
        ctx = iv.TurnContext(
            session_id=sid,
            problem=parts.problems[meta.problem_id],
            events=events,
            state=state,
            mode=parts.reply_mode,
            elapsed_ms=elapsed,
        )
        async for part in parts.interviewer.reply(ctx):
            frame = await _apply(parts, sid, part)
            if frame is not None:
                yield _sse(frame)
    except ActionRefused as exc:
        yield _sse(ErrorFrame(error=describe(exc)[1]))
    except Exception as exc:
        logger.error("interviewer failed session_id=%s type=%s", sid, type(exc).__name__)
        yield _sse(
            ErrorFrame(
                error=describe(exc)[1].model_copy(
                    update={
                        "code": "interviewer_failed",
                        "message": "The interviewer could not answer. Try again.",
                    }
                )
            )
        )
    if numbers is not None:
        await numbers
    yield _sse(Done(state=await _state_after(parts, sid)))


def _start_numbers(parts: AppParts, sid: SessionId, text: str) -> "asyncio.Task[None] | None":
    """Look for stated numbers while the reply is written. It never fails the turn."""
    if parts.numbers is None:
        return None
    extractor = parts.numbers
    problem = parts.problems[parts.service.meta(sid).problem_id]

    async def run() -> None:
        try:
            await record_stated_numbers(parts.service, extractor, sid, problem, text)
        except Exception as exc:
            logger.error("stated numbers failed session_id=%s type=%s", sid, type(exc).__name__)

    return asyncio.create_task(run())


async def _apply(parts: AppParts, sid: SessionId, part: iv.ReplyPart) -> Frame | None:
    """Write what the interviewer asked for through the service, and return the frame."""
    if isinstance(part, iv.Delta):
        return Delta(text=part.text) if parts.reply_mode == "streamed" else None
    applied = await run_in_threadpool(apply_part, parts.service, sid, part)
    if applied is None or applied.kind == "stage":
        return None  # the candidate is not told about stages
    if applied.kind == "said":
        return InterviewerSaid(event=applied.event)
    if applied.kind == "withheld":
        return Withheld(event=applied.event, reason=applied.reason or "withheld")
    if applied.kind == "hint":
        return HintGiven(event=applied.event)
    return HintOffered(event=applied.event)
