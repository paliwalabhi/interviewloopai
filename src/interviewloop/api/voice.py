"""The voice socket (api.md, "Voice"). Checks who may connect, then hands over to the conductor."""

import logging

from fastapi import APIRouter, WebSocket
from fastapi.concurrency import run_in_threadpool

from interviewloop.api.origin import REFUSED, own_origin
from interviewloop.api.parts import AppParts
from interviewloop.events import SessionId, UnknownSessionError
from interviewloop.voice.conductor import Conductor

logger = logging.getLogger(__name__)

router = APIRouter()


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
    except UnknownSessionError:
        await websocket.close(code=REFUSED)
        return
    if meta.mode != "voice" or state.ended:
        logger.info("voice refused session_id=%s reason=session", sid)
        await websocket.close(code=REFUSED)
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
        voice.hub.release(sid, conductor)
        logger.info("voice closed session_id=%s", sid)
