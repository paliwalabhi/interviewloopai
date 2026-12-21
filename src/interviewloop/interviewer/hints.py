"""Facts about whether the candidate seems stuck, and the rules for giving a hint.

The model decides only whether to give the next hint. Code supplies the facts, enforces the
ladder and the gap between hints, and writes the hint text from the problem file.
"""

import re
from dataclasses import dataclass

from interviewloop.content_format import Problem
from interviewloop.events import CodeSnapshot, Diagram, Event, Hint, TestRun, Turn
from interviewloop.session import HintTiming

MIN_HINT_GAP_MS = 120_000
FAILING_STREAK = 3

# The candidate asking for help, in the first person. A word such as "stuck" in an answer about the
# design ("a stuck agent is released by a timeout") is not a request.
_ASKS_FOR_HELP = re.compile(
    r"\b(?:get|have|give|need|want|take|any|another|one more|some)(?: me)?"
    r"(?: a| an| another| any| the next)? (?:hint|clue|nudge)s?\b"
    r"|\bhints?,? please\b|\bhelp me\b|\bno idea\b|\b(?:don'?t|do not) know\b"
    r"|\bnot sure how\b|\bwhere (?:do|should) i (?:start|begin)\b"
    r"|\b(?:i am|i'm|im|we are|we're)(?: really| totally| completely| a bit)? "
    r"(?:stuck|lost)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class StuckFacts:
    asked: bool  # the candidate's words look like a request for help
    silent_before_ms: int  # quiet time before this turn
    failing_streak: int  # visible test runs in a row that failed the same way

    def seems_stuck(self, timing: HintTiming) -> bool:
        return (
            self.asked
            or self.silent_before_ms >= timing.stuck_after_ms
            or self.failing_streak >= FAILING_STREAK
        )


def stuck_facts(events: list[Event], turn_at_ms: int, turn_text: str) -> StuckFacts:
    """``events`` are the events before the candidate's turn."""
    last = 0
    for item in events:
        body = item.event
        if (isinstance(body, Turn) and body.speaker == "candidate") or isinstance(
            body, (CodeSnapshot, Diagram)
        ):
            last = body.at_ms
    runs = [e.event for e in events if isinstance(e.event, TestRun) and e.event.suite == "visible"]
    streak = 0
    for run in reversed(runs):
        if run.failed == 0 or (streak and run.failures != runs[-1].failures):
            break
        streak += 1
    return StuckFacts(
        asked=_ASKS_FOR_HELP.search(turn_text) is not None,
        silent_before_ms=max(0, turn_at_ms - last),
        failing_streak=streak,
    )


def given_levels(events: list[Event]) -> list[int]:
    return [e.event.level for e in events if isinstance(e.event, Hint)]


def hint_available(problem: Problem, events: list[Event], now_ms: int, spaced: bool = True) -> bool:
    """Is there a next step on the ladder, and has enough time passed since the last hint?"""
    given = [e.event for e in events if isinstance(e.event, Hint)]
    if not any(h.level == len(given) + 1 for h in problem.hints):
        return False
    return not spaced or not given or now_ms - given[-1].at_ms >= MIN_HINT_GAP_MS
