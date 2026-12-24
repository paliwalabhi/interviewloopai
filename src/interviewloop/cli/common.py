"""What the commands share."""

import sys
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import TypeVar

from pydantic import ValidationError
from pydantic_settings import BaseSettings

from interviewloop.content_format import Rubric
from interviewloop.evaluator.evaluate import Evaluation, evaluate
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.report import render
from interviewloop.events import Event
from interviewloop.models.base import Provider
from interviewloop.settings import StorageSettings

PROBLEMS_DIR = Path("content/problems")


class Connection:
    """A provider, and a way to read this month's paid spend."""

    def __init__(self, provider: Provider, month_spend_usd: Callable[[], float], cap_usd: float):
        self.provider = provider
        self.month_spend_usd = month_spend_usd
        self.cap_usd = cap_usd


Connect = Callable[[str], AbstractAsyncContextManager[Connection]]


class SettingsLoadError(Exception):
    """Settings could not be loaded. Not a ``ValueError``, so that only ``main`` catches it."""


_SettingsT = TypeVar("_SettingsT", bound=BaseSettings)


def _load(settings: type[_SettingsT]) -> _SettingsT:
    """Every command loads its settings through here, so that all of them report it alike."""
    try:
        return settings()
    except ValidationError as exc:
        first = exc.errors(include_url=False, include_input=False)[0]
        # The variable's name, when one value is at fault. Never the value.
        name = "".join(f"{part}: " for part in first["loc"])
        raise SettingsLoadError(f"{name}{first['msg']}") from None


def _say(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def _complain(text: str) -> None:
    sys.stderr.write(text if text.endswith("\n") else text + "\n")


def _db_path(given: Path | None) -> Path:
    return given if given is not None else _load(StorageSettings).db_path


def _write(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def _spend_line(before: float, after: float, cap_usd: float) -> str:
    """This run's paid spend and the month's, as the reports print it."""
    return (
        f"Paid spend this run ${after - before:.4f}. Month so far ${after:.4f} of ${cap_usd:.2f}."
    )


async def _score(
    connection: Connection,
    rubric: Rubric,
    events: list[Event],
    facts: Facts,
    pace_seconds: float,
    session_id: str,
) -> Evaluation:
    """Evaluate a stored session and print the report."""
    before = connection.month_spend_usd()
    evaluation = await evaluate(
        connection.provider, rubric, events, facts, pace_seconds=pace_seconds
    )
    after = connection.month_spend_usd()
    spend_line = _spend_line(before, after, connection.cap_usd)
    _say(render(evaluation, rubric, spend_line=spend_line, session_id=session_id))
    return evaluation
