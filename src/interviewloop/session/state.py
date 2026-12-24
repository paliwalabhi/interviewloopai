"""What a session looks like at one moment, worked out from its log.

State is never stored. ``state_from_events`` rebuilds it from the log, the problem and a
clock reading, so a restarted server and a replay agree with the live session.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from interviewloop.content_format import Problem
from interviewloop.events import (
    CodeSnapshot,
    Diagram,
    Event,
    Hint,
    PhaseEntered,
    Probe,
    SessionEnded,
    TestRun,
    Turn,
)
from interviewloop.session.questions import Question, split_questions

HINT_OFFER_TOPIC = "hint_offer"
HINT_OFFER_TEXT = "Would you like a hint?"
# A spoken interview's question that points the candidate back to the statement. Shown, never
# scored by itself.
REDIRECT_TOPIC = "redirect"
_MS_PER_MINUTE = 60_000


@dataclass(frozen=True)
class SessionState:
    stage: str | None  # None before the first stage and after the end
    stage_ends_ms: int | None  # the stage's planned end, a guideline that moves nothing
    # When the interview ends: the planned minutes of every stage of every question
    session_ends_ms: int | None
    hints_given: int  # 0 to 3
    hint_offer_open: bool  # an offer is waiting for the candidate's answer
    last_offer_at_ms: int | None
    stuck_for_ms: int  # time since the last new code, drawing or candidate turn
    hidden_tests_released: bool
    ended: bool
    end_due: bool  # the planned time is over and the end is not yet recorded
    question_index: int = 0  # the question open now, from 0; the last one after the end
    question_count: int = 1
    # When the open question's time is over: its start plus the minutes of its stages. None after
    # the end. With one question it is `session_ends_ms`.
    question_ends_ms: int | None = None
    # The open question's time is over, a later question waits and it has not started yet
    next_question_due: bool = False


def next_stage_id(problem: Problem, stage: str) -> str | None:
    ids = [s.id for s in problem.stages]
    if stage not in ids:
        return None
    index = ids.index(stage) + 1
    return ids[index] if index < len(ids) else None


def awaited_hidden_run(events: list[Event], problem: Problem) -> int | None:
    """The last code snapshot of an ended session, if the hidden tests have not run on it.

    It is the one test run an ended session accepts, and what scoring waits for.
    """
    ended = any(isinstance(item.event, SessionEnded) for item in events)
    return _unrun_last_code(events, problem) if ended else None


def _unrun_last_code(events: list[Event], problem: Problem) -> int | None:
    if problem.hidden_tests_stage is None:
        return None
    last_code: int | None = None
    ran: set[int] = set()
    for item in events:
        body = item.event
        if isinstance(body, CodeSnapshot):
            last_code = item.seq
        elif isinstance(body, TestRun) and body.suite == "hidden":
            ran.add(body.code_seq)
    return last_code if last_code not in ran else None


def awaited_hidden_runs(questions: Sequence[Question], problems: Sequence[Problem]) -> set[int]:
    """For each finished question, its last code snapshot if the hidden tests have not run on it.

    A finished question takes one more thing, the hidden run on that code, and scoring waits for
    every one. ``problems`` are the questions' problems, in the same order.
    """
    awaited: set[int] = set()
    for question, problem in zip(questions, problems, strict=False):
        seq = _unrun_last_code(question.events, problem) if question.closed else None
        if seq is not None:
            awaited.add(seq)
    return awaited


def session_state(events: list[Event], problems: Sequence[Problem], now_ms: int) -> SessionState:
    """The state of a session of one or more questions. ``problems`` lists every question's
    problem in order, as the session's metadata names them.

    Each question has the planned minutes of its own stages, from when it started. The state is
    the open question's, and the session ends when the last question's time is over.
    """
    questions = split_questions(events, [p.id for p in problems])
    question = questions[-1]
    problem = problems[question.index]
    state = state_from_events(
        question.events, problem, now_ms, started_at_ms=question.started_at_ms
    )
    later = problems[question.index + 1 :]
    if not later:
        return replace(
            state,
            question_index=question.index,
            question_count=len(problems),
            question_ends_ms=state.session_ends_ms,
        )
    question_ends = state.session_ends_ms
    session_ends = (
        None
        if question_ends is None
        else question_ends + sum(_minutes(p) for p in later) * _MS_PER_MINUTE
    )
    return replace(
        state,
        session_ends_ms=session_ends,
        end_due=False,
        question_index=question.index,
        question_count=len(problems),
        question_ends_ms=question_ends,
        next_question_due=state.end_due,
    )


def _minutes(problem: Problem) -> int:
    return sum(s.minutes for s in problem.stages)


def state_from_events(
    events: list[Event], problem: Problem, now_ms: int, *, started_at_ms: int = 0
) -> SessionState:
    """The state of one question, from its events. ``started_at_ms`` is when it started, so its
    planned end is that plus the minutes of its stages."""
    stage: str | None = None
    entered_at = started_at_ms
    ended = False
    hints = 0
    last_activity = started_at_ms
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
            hidden_released = hidden_released or problem.hidden_tests_stage is not None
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
    stage_ends: int | None = None
    session_ends: int | None = None
    if stage is not None and not ended and stage in minutes:
        stage_ends = entered_at + minutes[stage] * _MS_PER_MINUTE
        session_ends = started_at_ms + sum(minutes.values()) * _MS_PER_MINUTE
    return SessionState(
        stage=None if ended else stage,
        stage_ends_ms=stage_ends,
        session_ends_ms=session_ends,
        hints_given=hints,
        hint_offer_open=offer_open,
        last_offer_at_ms=last_offer,
        stuck_for_ms=max(0, now_ms - last_activity),
        hidden_tests_released=hidden_released,
        ended=ended,
        end_due=session_ends is not None and now_ms >= session_ends,
        question_ends_ms=session_ends,
    )
