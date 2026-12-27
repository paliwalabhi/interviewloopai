"""The voice socket (api.md, "Voice"). Checks who may connect, then hands over to the conductor."""

import logging

from fastapi import APIRouter, WebSocket
from fastapi.concurrency import run_in_threadpool

from interviewloop.api.origin import REFUSED, own_origin
from interviewloop.api.parts import AppParts
from interviewloop.events import SessionId, UnknownSessionError
from interviewloop.models.base import SpendCapReached
from interviewloop.voice.conductor import Conductor, VoiceParts

logger = logging.getLogger(__name__)

router = APIRouter()

# The browser shows the reason sent with this close code (web/src/voice/connection.ts).
SPEND_CAP_CLOSE = 4402
SPEND_CAP_REASON = "The monthly spending cap is reached, so type your answers instead."


def origin_allowed(websocket: WebSocket, listed: tuple[str, ...]) -> bool:
    """Browsers do not apply CORS to WebSockets, so the page's origin is checked here.

    The `Host` must name this machine first, even for a listed origin: after DNS rebinding a
    foreign page's Host and Origin agree with each other, so comparing them alone proves nothing.
    """
    origin = websocket.headers.get("origin")
    own = own_origin(websocket.url.scheme, websocket.headers.get("host", ""))
    if not origin or own is None:
        return False
    return origin == own or origin in listed


def check_spend(voice: VoiceParts, seconds_left: float) -> None:
    """Raise SpendCapReached if listening and the voice together could pass the cap."""
    meters = [m for m in (voice.speech.meter, voice.voice.meter) if m is not None]
    if meters:
        meters[0].check_session(seconds_left, *meters[1:])


@router.websocket("/sessions/{session_id}/voice")
async def voice_socket(websocket: WebSocket, session_id: str) -> None:
    parts: AppParts = websocket.app.state.parts
    voice = parts.voice
    sid = SessionId(session_id)
    if voice is None or not origin_allowed(websocket, voice.origins):
        logger.info("voice refused session_id=%s reason=origin", sid)
        await websocket.close(code=REFUSED)
        return
    try:
        meta = await run_in_threadpool(parts.service.meta, sid)
        state = await run_in_threadpool(parts.service.state, sid)
        elapsed_ms = await run_in_threadpool(parts.service.elapsed_ms, sid)
    except UnknownSessionError:
        await websocket.close(code=REFUSED)
        return
    if meta.mode != "voice" or state.ended:
        logger.info("voice refused session_id=%s reason=session", sid)
        await websocket.close(code=REFUSED)
        return
    # A session with no planned end could cost any amount, so only free speech passes.
    ends_ms = state.session_ends_ms if state.session_ends_ms is not None else 2**62
    seconds_left = max(0, ends_ms - elapsed_ms) / 1000
    try:
        await run_in_threadpool(check_spend, voice, seconds_left)
    except SpendCapReached:
        logger.info("voice refused session_id=%s reason=spend_cap", sid)
        # A browser is told nothing about a socket refused before it opens, so this one opens
        # and closes at once, before any speech connection.
        await websocket.accept()
        await websocket.close(code=SPEND_CAP_CLOSE, reason=SPEND_CAP_REASON)
        return
    # The open question's problem gives speech to text its vocabulary.
    problem = await run_in_threadpool(parts.service.problem_of, sid)
    conductor = Conductor(parts.service, problem, sid, voice, numbers=parts.numbers)
    if not voice.hub.claim(sid, conductor):
        logger.info("voice refused session_id=%s reason=already_open", sid)
        await websocket.close(code=REFUSED)
        return
    try:
        await websocket.accept()
        logger.info("voice opened session_id=%s", sid)
        await conductor.run(websocket)
    finally:
        last = voice.hub.release(sid, conductor)
        logger.info("voice closed session_id=%s", sid)
        if last:
            # Nothing may be awaited between the release and this: the voice lets go of its
            # connection first, so an interview that starts meanwhile opens its own.
            await voice.voice.aclose()
