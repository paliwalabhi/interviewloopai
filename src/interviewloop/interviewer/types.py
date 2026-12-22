"""What an interviewer is given and what it may answer with.

The API writes each part through the session service, so the interviewer never writes the log.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

from interviewloop.content_format import Problem
from interviewloop.events import Event, SessionId
from interviewloop.session import SessionState
from interviewloop.settings import ReplyMode

FALLBACK_LINE = "Let me not answer that directly. Where would you start?"


@dataclass(frozen=True)
class TurnContext:
    session_id: SessionId
    problem: Problem
    events: list[Event]  # the log, with the candidate's turn already recorded
    state: SessionState
    mode: ReplyMode
    elapsed_ms: int  # now, since the session began
    spoken: bool = False  # the reply will be read aloud, so it is asked for in a spoken style


@dataclass(frozen=True)
class Delta:
    """A piece of the reply. Only in ``streamed`` mode."""

    text: str


@dataclass(frozen=True)
class Said:
    """The whole reply, already checked. Recorded as the interviewer's turn."""

    text: str


@dataclass(frozen=True)
class Withheld:
    """The reply was not allowed. The fixed line is recorded instead."""

    reason: str


@dataclass(frozen=True)
class EnterStage:
    """The conversation has reached a later stage. The candidate is not told."""

    stage: str


@dataclass(frozen=True)
class GiveHint:
    """Record the next hint from the problem file."""


@dataclass(frozen=True)
class OfferHint:
    """Record an offer of a hint. No hint is given until the candidate accepts."""


ReplyPart = Delta | Said | Withheld | EnterStage | GiveHint | OfferHint


class Interviewer(Protocol):
    def reply(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        """The answer to the candidate's last turn, which is already in ``ctx.events``."""
        ...

    def nudge(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        """What to do when the candidate has been quiet. Usually nothing or a hint offer."""
        ...
