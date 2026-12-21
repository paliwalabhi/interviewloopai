"""What a session looks like at one moment, worked out from its log.

State is never stored. ``state_from_events`` rebuilds it from the log, the problem and a
clock reading, so a restarted server and a replay agree with the live session.
"""

from dataclasses import dataclass
from typing import Literal

from interviewloop.content_format import Problem
from interviewloop.events import (
    CodeSnapshot,
    DeadlineMode,
    Diagram,
    Event,
    Hint,
    PhaseEntered,
    Probe,
    SessionEnded,
    Turn,
)

HINT_OFFER_TOPIC = "hint_offer"
HINT_OFFER_TEXT = "Would you like a hint?"
_MS_PER_MINUTE = 60_000


@dataclass(frozen=True)
class DeadlinePolicy:
    """What happens when a stage's time runs out (see ``DeadlineMode``)."""

    mode: DeadlineMode = "auto"
    grace_ms: int = 60_000


@dataclass(frozen=True)
class DueMove:
    """A change of stage that code must make now, as if it had happened at ``at_ms``."""

    kind: Literal["next_stage", "end"]
    at_ms: int


@dataclass(frozen=True)
class SessionState:
    stage: str | None  # None before the first stage and after the end
    stage_ends_ms: int | None
    session_ends_ms: int | None  # when the interview ends if every stage runs its full time
    hints_given: int  # 0 to 3
    hint_offer_open: bool  # an offer is waiting for the candidate's answer
    last_offer_at_ms: int | None
    stuck_for_ms: int  # time since the last new code, drawing or candidate turn
    overrun_warning: bool  # past the deadline in ``grace`` or ``warn`` mode
    hidden_tests_released: bool
    ended: bool
    due: DueMove | None  # a stage change that is overdue at this moment


def next_stage_id(problem: Problem, stage: str) -> str | None:
    ids = [s.id for s in problem.stages]
    if stage not in ids:
        return None
    index = ids.index(stage) + 1
    return ids[index] if index < len(ids) else None


def _remaining_ms(problem: Problem, stage: str) -> int:
    ids = [s.id for s in problem.stages]
    if stage not in ids:
        return 0
    return sum(s.minutes for s in problem.stages[ids.index(stage) + 1 :]) * _MS_PER_MINUTE


def state_from_events(
    events: list[Event], problem: Problem, policy: DeadlinePolicy, now_ms: int
) -> SessionState:
    stage: str | None = None
    entered_at = 0
    ended = False
    hints = 0
    last_activity = 0
    offer_open = False
    last_offer: int | None = None
    hidden_entered = False
    hidden_released = False
    for item in events:
        body = item.event
        if isinstance(body, PhaseEntered):
            if hidden_entered and body.phase != problem.hidden_tests_stage:
                hidden_released = True
            if body.phase == problem.hidden_tests_stage:
                hidden_entered = True
            stage, entered_at = body.phase, body.at_ms
        elif isinstance(body, SessionEnded):
            ended = True
            hidden_released = hidden_released or hidden_entered
        elif isinstance(body, Hint):
            hints += 1
            offer_open = False
        elif isinstance(body, Probe) and body.topic == HINT_OFFER_TOPIC:
            offer_open, last_offer = True, body.at_ms
        elif isinstance(body, Turn) and body.speaker == "candidate":
            last_activity = body.at_ms
            offer_open = False
        elif isinstance(body, (CodeSnapshot, Diagram)):
            last_activity = body.at_ms

    minutes = {s.id: s.minutes for s in problem.stages}
    ends: int | None = None
    if stage is not None and not ended and stage in minutes:
        ends = entered_at + minutes[stage] * _MS_PER_MINUTE
    session_ends = None if ends is None or stage is None else ends + _remaining_ms(problem, stage)

    due: DueMove | None = None
    overrun = False
    if ends is not None and stage is not None:
        move_at = ends + policy.grace_ms if policy.mode == "grace" else ends
        if policy.mode != "warn" and now_ms >= move_at:
            kind: Literal["next_stage", "end"] = (
                "next_stage" if next_stage_id(problem, stage) is not None else "end"
            )
            due = DueMove(kind, move_at)
        overrun = policy.mode != "auto" and now_ms > ends and due is None
    return SessionState(
        stage=None if ended else stage,
        stage_ends_ms=ends,
        session_ends_ms=session_ends,
        hints_given=hints,
        hint_offer_open=offer_open,
        last_offer_at_ms=last_offer,
        stuck_for_ms=max(0, now_ms - last_activity),
        overrun_warning=overrun,
        hidden_tests_released=hidden_released,
        ended=ended,
        due=due,
    )
