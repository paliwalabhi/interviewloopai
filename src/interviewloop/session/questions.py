"""The questions of a session, as slices of its one log.

A session asks one question or several, each a problem, in the order its metadata lists them. The
first starts with the session. Each later one starts at a `question_started` event. Every other
event belongs to the question that was open when it was written, except a test run, which belongs
to the question of the code it ran on: the hidden tests of a finished question run after the next
one has started.

Each slice holds the events of one question with their own `seq`, so a quote names the same event
in the slice and in the log. A slice never holds a `question_started` event.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from interviewloop.events import CodeSnapshot, Event, QuestionStarted, SessionEnded, TestRun


@dataclass(frozen=True)
class Question:
    index: int  # from 0
    problem_id: str
    started_at_ms: int
    events: list[Event]
    # A later question has started or the session has ended, so nothing more is written to it.
    closed: bool


def split_questions(events: Sequence[Event], problem_ids: Sequence[str]) -> list[Question]:
    """The questions that have started, in order. The first always has, even in an empty log."""
    starts: list[tuple[int, str, int]] = [(0, problem_ids[0], 0)]
    slices: list[list[Event]] = [[]]
    owner: dict[int, int] = {}  # code snapshot seq -> question index
    ended = False
    for item in events:
        body = item.event
        if isinstance(body, QuestionStarted):
            starts.append((body.index, body.problem_id, body.at_ms))
            slices.append([])
            continue
        current = len(slices) - 1
        if isinstance(body, CodeSnapshot):
            owner[item.seq] = current
        elif isinstance(body, SessionEnded):
            ended = True
        target = owner.get(body.code_seq, current) if isinstance(body, TestRun) else current
        slices[target].append(item)
    last = len(slices) - 1
    return [
        Question(
            index=index,
            problem_id=problem_id,
            started_at_ms=at_ms,
            events=slices[position],
            closed=position < last or ended,
        )
        for position, (index, problem_id, at_ms) in enumerate(starts)
    ]


def current_question(events: Sequence[Event], problem_ids: Sequence[str]) -> Question:
    """The question open now, or the last one once the session has ended."""
    return split_questions(events, problem_ids)[-1]
