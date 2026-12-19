"""What the API needs from an interviewer, and a scripted one for tests and demos.

The real interviewer arrives in a later change. It returns the same parts.
"""

from collections.abc import AsyncIterator, Sequence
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
class GiveHint:
    """Record the next hint from the problem file."""


@dataclass(frozen=True)
class OfferHint:
    """Record an offer of a hint. No hint is given until the candidate accepts."""


ReplyPart = Delta | Said | Withheld | GiveHint | OfferHint


class Interviewer(Protocol):
    def reply(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]: ...


class ScriptedInterviewer:
    """Answers each candidate turn from a script. A string is a reply; a list is parts.

    After the script runs out it keeps saying "Go on."
    """

    def __init__(self, turns: Sequence[str | Sequence[ReplyPart]] = ()) -> None:
        self._turns = list(turns)
        self._next = 0

    async def reply(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        item: str | Sequence[ReplyPart] = (
            self._turns[self._next] if self._next < len(self._turns) else "Go on."
        )
        self._next += 1
        parts: Sequence[ReplyPart]
        if isinstance(item, str):
            words = item.split(" ")
            parts = [
                *([Delta(w + " ") for w in words] if ctx.mode == "streamed" else []),
                Said(item),
            ]
        else:
            parts = item
        for part in parts:
            yield part
