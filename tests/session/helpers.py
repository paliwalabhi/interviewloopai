"""Shared pieces for the session tests."""

from pathlib import Path

from interviewloop.content_format import Problem, load_pair
from interviewloop.events import Event, NewEvent

ROOT = Path(__file__).parents[2]
START_MS = 1_800_000_000_000


def problem(problem_id: str) -> Problem:
    return load_pair(ROOT / "content" / "problems" / problem_id)[0]


def numbered(events: list[NewEvent]) -> list[Event]:
    return [Event(seq=i, event=e) for i, e in enumerate(events, start=1)]
