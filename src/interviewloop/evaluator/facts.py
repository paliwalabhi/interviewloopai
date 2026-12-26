"""Facts that code computes from the session log. The model never sets these."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from interviewloop.content_format import Problem
from interviewloop.events import (
    CodeSnapshot,
    Event,
    Hint,
    IntegritySignal,
    PhaseEntered,
    StatedNumber,
    TestRun,
)

NumberStatus = Literal["in_range", "below", "above", "none"]


class NumberFact(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    status: NumberStatus


class Facts(BaseModel):
    model_config = ConfigDict(frozen=True)

    final_code_seq: int | None = None
    hidden_pass_rate: float | None = None
    visible_pass_rate: float | None = None
    test_runs: int = 0
    visible_test_runs: int = 0
    first_visible_run_seq: int | None = None
    hint_count: int = 0
    max_hint_level: int = 0
    stages_reached: tuple[str, ...] = ()
    paste_count: int = 0
    focus_loss_count: int = 0
    numbers: tuple[NumberFact, ...] = ()


def _rate(run: TestRun) -> float | None:
    if run.suite == "hidden" and run.outcome != "ran":
        return 0.0  # code that does not load or finish fails every hidden test
    total = run.passed + run.failed
    return run.passed / total if total else None


def _final_run_rate(events: list[Event], suite: str, code_seq: int | None) -> float | None:
    """Pass rate of the latest run of this suite on the final code snapshot."""
    if code_seq is None:
        return None
    rate: float | None = None
    for item in events:
        body = item.event
        if isinstance(body, TestRun) and body.suite == suite and body.code_seq == code_seq:
            rate = _rate(body)
    return rate


def _numbers(events: list[Event], problem: Problem) -> tuple[NumberFact, ...]:
    latest: dict[str, float] = {}
    for item in events:
        body = item.event
        if isinstance(body, StatedNumber):
            latest[body.label.casefold()] = body.value
    facts: list[NumberFact] = []
    for reference in problem.reference_ranges:
        value = latest.get(reference.label.casefold())
        status: NumberStatus
        if value is None:
            status = "none"
        elif value < reference.low:
            status = "below"
        elif value > reference.high:
            status = "above"
        else:
            status = "in_range"
        facts.append(NumberFact(label=reference.label, status=status))
    return tuple(facts)


def compute_facts(events: list[Event], problem: Problem) -> Facts:
    final_code_seq: int | None = None
    stages: list[str] = []
    hints: list[int] = []
    paste = focus_loss = test_runs = visible_runs = 0
    first_visible: int | None = None
    for item in events:
        body = item.event
        if isinstance(body, CodeSnapshot):
            final_code_seq = item.seq
        elif isinstance(body, PhaseEntered) and body.phase not in stages:
            stages.append(body.phase)
        elif isinstance(body, Hint):
            hints.append(body.level)
        elif isinstance(body, IntegritySignal):
            if body.signal == "paste":
                paste += 1
            else:
                focus_loss += 1
        elif isinstance(body, TestRun):
            test_runs += 1
            if body.suite == "visible":
                visible_runs += 1
                first_visible = first_visible or item.seq
    return Facts(
        final_code_seq=final_code_seq,
        hidden_pass_rate=_final_run_rate(events, "hidden", final_code_seq),
        visible_pass_rate=_final_run_rate(events, "visible", final_code_seq),
        test_runs=test_runs,
        visible_test_runs=visible_runs,
        first_visible_run_seq=first_visible,
        hint_count=len(hints),
        max_hint_level=max(hints, default=0),
        stages_reached=tuple(stages),
        paste_count=paste,
        focus_loss_count=focus_loss,
        numbers=_numbers(events, problem),
    )
