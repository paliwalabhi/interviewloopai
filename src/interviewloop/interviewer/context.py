"""Reads from the session what the interviewer is given on a turn."""

from interviewloop.content_format import Problem
from interviewloop.events import Event, SessionId
from interviewloop.interviewer.types import TurnContext
from interviewloop.session import SessionService, SessionState
from interviewloop.settings import ReplyMode


def turn_context(
    service: SessionService,
    sid: SessionId,
    problem: Problem,
    *,
    mode: ReplyMode,
    spoken: bool = False,
    state: SessionState | None = None,
    events: list[Event] | None = None,
) -> TurnContext:
    """A ``state`` or ``events`` the caller passes is used as it is and not read again. The
    events may hold words that are not written yet."""
    # The state first: reading it ends a session whose time is over, which the events then hold.
    if state is None:
        state = service.state(sid)
    if events is None:
        events = service.events(sid)
    return TurnContext(
        session_id=sid,
        problem=problem,
        events=events,
        state=state,
        mode=mode,
        elapsed_ms=service.elapsed_ms(sid),
        spoken=spoken,
    )
