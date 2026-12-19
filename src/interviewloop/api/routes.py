"""The routes. They parse the request, call the session service and shape the response."""

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from interviewloop.api.errors import NoTestsError, describe
from interviewloop.api.models import (
    Accepted,
    AdvanceIn,
    CodeIn,
    CreateSession,
    Delta,
    DiagramIn,
    Done,
    ErrorFrame,
    EventList,
    Frame,
    Health,
    HintGiven,
    HintOffered,
    IntegrityIn,
    InterviewerSaid,
    NudgeOut,
    ProblemList,
    ProblemOut,
    SessionOut,
    StateOut,
    TestSuiteOut,
    TurnIn,
    Withheld,
)
from interviewloop.api.parts import AppParts
from interviewloop.events import Event, SessionId
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.apply import apply_part
from interviewloop.interviewer.numbers import record_stated_numbers
from interviewloop.session import (
    ActionRefused,
    BrowserTestRun,
    HiddenTestsLockedError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


def _parts(request: Request) -> AppParts:
    parts: AppParts = request.app.state.parts
    return parts


def _state(parts: AppParts, sid: SessionId) -> StateOut:
    state = parts.service.state(sid)
    meta = parts.service.meta(sid)
    return StateOut.of(state, parts.service.elapsed_ms(sid), meta.deadline_mode, meta.grace_seconds)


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


@router.post("/sessions", status_code=201)
def create_session(body: CreateSession, request: Request) -> SessionOut:
    parts = _parts(request)
    sid = parts.service.start(body.problem_id)
    return SessionOut(
        session_id=sid,
        problem=ProblemOut.of(parts.problems[body.problem_id], parts.files.get(body.problem_id)),
        state=_state(parts, sid),
    )


@router.get("/sessions/{session_id}")
def get_session(session_id: str, request: Request) -> SessionOut:
    parts = _parts(request)
    sid = SessionId(session_id)
    state = _state(parts, sid)
    problem = parts.problems[parts.service.meta(sid).problem_id]
    return SessionOut(
        session_id=sid, problem=ProblemOut.of(problem, parts.files.get(problem.id)), state=state
    )


@router.get("/sessions/{session_id}/state")
def get_state(session_id: str, request: Request) -> StateOut:
    return _state(_parts(request), SessionId(session_id))


@router.get("/sessions/{session_id}/events")
def get_events(
    session_id: str, request: Request, after: Annotated[int, Query(ge=0)] = 0
) -> EventList:
    return EventList(events=_parts(request).service.events(SessionId(session_id), after))


@router.post("/sessions/{session_id}/code", status_code=201)
def post_code(session_id: str, body: CodeIn, request: Request) -> Event:
    return _parts(request).service.code_snapshot(SessionId(session_id), body.code, body.language)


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
def post_advance(session_id: str, body: AdvanceIn, request: Request) -> StateOut:
    parts = _parts(request)
    sid = SessionId(session_id)
    parts.service.advance(sid, body.from_stage)
    return _state(parts, sid)


@router.post("/sessions/{session_id}/end")
def post_end(session_id: str, request: Request) -> StateOut:
    parts = _parts(request)
    sid = SessionId(session_id)
    parts.service.end(sid)
    return _state(parts, sid)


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
    return NudgeOut(offer=offer, state=await run_in_threadpool(_state, parts, sid))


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
    yield _sse(Done(state=await run_in_threadpool(_state, parts, sid)))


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
    if applied is None:
        return None
    if applied.kind == "said":
        return InterviewerSaid(event=applied.event)
    if applied.kind == "withheld":
        return Withheld(event=applied.event, reason=applied.reason or "withheld")
    if applied.kind == "hint":
        return HintGiven(event=applied.event)
    return HintOffered(event=applied.event)
