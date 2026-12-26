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


class MixedRunError(ValueError):
    """A run's saved results came from something else. The run stops before any model call."""


class Versions(BaseModel):
    """What produced one saved result. A run holds only results that agree with the resume."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str
    prompt: str  # a hash of what the model is asked
    rubric: str


def check_versions(run_id: str, result: str, saved: Versions | None, now: Versions) -> None:
    """Refuse to resume a run on a saved ``result`` that this run would not have produced."""
    if saved is None:
        why = (
            f"it did not record the model, prompt and rubric version of {result}, "
            "because an earlier version of interviewloop saved it"
        )
    else:
        differences = [
            f"{name} was {before}, now {after}"
            for name, before, after in (
                ("model", saved.model, now.model),
                ("prompt", saved.prompt[:12], now.prompt[:12]),
                ("rubric version", f'"{saved.rubric}"', f'"{now.rubric}"'),
            )
            if before != after
        ]
        if not differences:
            return
        why = f"{result} differs: {'; '.join(differences)}"
    raise MixedRunError(
        f"run {run_id} cannot be resumed: {why}. Its results would mix with new ones. "
        "Nothing was run. Start a new run with another --run-id."
    )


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
