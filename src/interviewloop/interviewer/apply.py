"""Write what the interviewer asked for, through the session service.

The interviewer only yields parts. This turns each part into an event, so the API and the terminal
mock do the same thing. A `Delta` is never written: it is only text on its way to the candidate.
"""

from dataclasses import dataclass
from typing import Literal

from interviewloop.events import Event, SessionId
from interviewloop.interviewer.types import (
    FALLBACK_LINE,
    Delta,
    EnterStage,
    GiveHint,
    ReplyPart,
    Said,
    Withheld,
)
from interviewloop.session import NoMoreHints, SessionService

AppliedKind = Literal["said", "withheld", "stage", "hint", "hint_offered"]


@dataclass(frozen=True)
class Applied:
    kind: AppliedKind
    event: Event
    reason: str | None = None  # only for `withheld`


def apply_part(service: SessionService, sid: SessionId, part: ReplyPart) -> Applied | None:
    """The event written for `part`, or None when nothing was written."""
    if isinstance(part, Delta):
        return None
    if isinstance(part, Said):
        return Applied("said", service.interviewer_turn(sid, part.text))
    if isinstance(part, Withheld):
        return Applied("withheld", service.interviewer_turn(sid, FALLBACK_LINE), part.reason)
    if isinstance(part, EnterStage):
        entered = service.enter_stage(sid, part.stage)
        return Applied("stage", entered[-1]) if entered else None
    if isinstance(part, GiveHint):
        hint = service.give_hint(sid)
        return None if isinstance(hint, NoMoreHints) else Applied("hint", hint)
    offer = service.offer_hint(sid)
    return None if isinstance(offer, NoMoreHints) else Applied("hint_offered", offer)
