"""Shared types: one unit of model work, the saved results, and a check's verdict."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict

from interviewloop.content_format import Problem, Rubric
from interviewloop.evaluator.evaluate import Evaluated, Evaluation, Failed
from interviewloop.evaluator.findings import RunFindings
from interviewloop.events import Event, SessionMeta


class CheckSetupError(ValueError):
    """A fixture is missing or wrong. The run stops before any model call."""


@dataclass(frozen=True)
class Case:
    """One planted session with its hand labels."""

    name: str
    meta: SessionMeta
    events: tuple[Event, ...]
    problem: Problem
    rubric: Rubric
    labels: RunFindings
    deletable: tuple[str, ...]

    @property
    def problem_kind(self) -> str:
        return self.name.rsplit("-", 1)[0]

    @property
    def tier(self) -> str:
        return self.name.rsplit("-", 1)[1]


@dataclass(frozen=True)
class Context:
    cases: dict[str, Case]


@dataclass(frozen=True)
class Unit:
    """One evaluation (three scoring runs) of one version of one session."""

    check: str
    session: str
    variant: str
    repeat: int
    events: tuple[Event, ...]

    @property
    def key(self) -> str:
        return f"{self.check}/{self.session}/{self.variant}/{self.repeat}"


class CheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    passed: bool
    numbers: tuple[tuple[str, str], ...]
    notes: tuple[str, ...] = ()
    calls: int = 0


class Results:
    """Every finished unit of the run, by key."""

    def __init__(self, entries: dict[str, tuple[Unit, Evaluation]]) -> None:
        self.entries = entries

    def evaluated(self, key: str) -> Evaluated | None:
        entry = self.entries.get(key)
        if entry is not None and isinstance(entry[1], Evaluated):
            return entry[1]
        return None

    def required(self, key: str) -> Evaluated:
        found = self.evaluated(key)
        if found is None:
            raise CheckSetupError(f"no finished evaluation for {key}")
        return found

    def failures(self) -> list[tuple[str, Failed]]:
        return [(k, e) for k, (_, e) in self.entries.items() if isinstance(e, Failed)]


class Check(NamedTuple):
    name: str
    plan: Callable[[Context], list[Unit]]
    judge: Callable[[Context, Results], CheckResult]
