"""What each planted session is to show, chosen by code (``docs/planted-sessions.md``)."""

from dataclasses import dataclass
from typing import Literal

from interviewloop.content_format import Problem, Rubric

Tier = Literal["weak", "mid", "strong"]
TIERS: tuple[Tier, ...] = ("weak", "mid", "strong")

Answer = Literal["present", "absent", "not_assessed"]


@dataclass(frozen=True)
class SessionPlan:
    tier: Tier
    # The stages the interview reaches, in order.
    stages: tuple[str, ...]
    # The levels of the hints given.
    hints: tuple[int, ...]
    # One answer for every signal that code does not compute.
    answers: dict[str, Answer]


def session_plan(problem: Problem, rubric: Rubric, tier: Tier) -> SessionPlan:
    """A weak session stops before the last two stages, takes two hints and shows one core signal
    in five. A mid session misses one core signal in four and every strong one. A strong session
    shows everything."""
    stages = tuple(s.id for s in problem.stages)
    hints: tuple[int, ...] = ()
    if tier == "weak":
        stages = stages[: max(1, len(stages) - 2)]
        hints = tuple(h.level for h in problem.hints[:2])

    answers: dict[str, Answer] = {}
    core = 0
    for signal in rubric.signals:
        if signal.computed is not None:
            continue
        if signal.stage is not None and signal.stage not in stages:
            answers[signal.id] = "not_assessed"
            continue
        shown = tier == "strong"
        if signal.weight == "core":
            if tier == "mid":
                shown = core % 4 != 2
            elif tier == "weak":
                shown = core % 5 == 0
            core += 1
        answers[signal.id] = "present" if shown else "absent"
    return SessionPlan(tier, stages, hints, answers)
