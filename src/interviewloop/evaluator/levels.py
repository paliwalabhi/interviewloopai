"""Turn signal answers into a level from 1 to 4. No model is involved."""

import math
from collections.abc import Sequence
from fractions import Fraction

from pydantic import BaseModel, ConfigDict

from interviewloop.content_format import Cap, Dimension, Rubric, Signal
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import Finding, RunFindings


class MissingFindingError(ValueError):
    """The findings have no answer for a signal the rubric lists."""


class DimensionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    dimension_id: str
    level: int | None
    level_before_caps: int | None
    caps_applied: tuple[str, ...]
    missing_for_next: tuple[str, ...]


class RunResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    dimensions: tuple[DimensionResult, ...]


def _finding(findings: RunFindings, signal: Signal) -> Finding:
    try:
        return findings.signals[signal.id]
    except KeyError:
        raise MissingFindingError(f"no finding for signal '{signal.id}'") from None


def _base_level(core: list[Finding], strong: list[Finding]) -> int | None:
    assessed_core = [f for f in core if f.answer != "not_assessed"]
    if not assessed_core:
        return None
    present = sum(1 for f in assessed_core if f.answer == "present")
    if present == len(assessed_core):
        if len(assessed_core) < len(core):
            return 2  # not every core signal was judged, so "all of them" is not shown
        assessed_strong = [f for f in strong if f.answer != "not_assessed"]
        strong_present = sum(1 for f in assessed_strong if f.answer == "present")
        if assessed_strong and strong_present * 2 >= len(assessed_strong):
            return 4
        return 3
    return 2 if present * 2 >= len(assessed_core) else 1


def _cap_applies(cap: Cap, facts: Facts) -> bool:
    if cap.hint_level_at_least is not None:
        return facts.max_hint_level >= cap.hint_level_at_least
    if cap.hidden_pass_rate_below is not None and facts.hidden_pass_rate is not None:
        return facts.hidden_pass_rate < cap.hidden_pass_rate_below
    return False


def level_for(
    dimension: Dimension, rubric: Rubric, findings: RunFindings, facts: Facts
) -> DimensionResult:
    signals = [s for s in rubric.signals if s.dimension == dimension.id]
    core = [(s, _finding(findings, s)) for s in signals if s.weight == "core"]
    strong = [(s, _finding(findings, s)) for s in signals if s.weight == "strong"]
    base = _base_level([f for _, f in core], [f for _, f in strong])

    level = base
    applied: list[str] = []
    if level is not None:
        for cap in rubric.caps:
            if cap.dimension == dimension.id and _cap_applies(cap, facts) and level > cap.max_level:
                level = cap.max_level
                applied.append(cap.id)

    missing: tuple[str, ...] = ()
    if base is not None and base < 3:
        missing = tuple(s.id for s, f in core if f.answer != "present")
    elif base == 3:
        missing = tuple(s.id for s, f in strong if f.answer != "present")
    return DimensionResult(
        dimension_id=dimension.id,
        level=level,
        level_before_caps=base,
        caps_applied=tuple(applied),
        missing_for_next=missing,
    )


def score_run(rubric: Rubric, findings: RunFindings, facts: Facts) -> RunResult:
    return RunResult(
        dimensions=tuple(level_for(d, rubric, findings, facts) for d in rubric.dimensions)
    )


def overall_level(levels: Sequence[int | None]) -> int | None:
    """The level of the whole interview: the mean over every dimension, rounded down.

    A dimension that was not assessed counts as 1, so ending early lowers the result. With none
    assessed there is nothing to score, and the answer is None.
    """
    if all(level is None for level in levels):
        return None
    return sum(1 if level is None else level for level in levels) // len(levels)


def overall_level_of_questions(questions: Sequence[Sequence[int | None] | None]) -> int | None:
    """The level of an interview with several questions: each question's mean over its
    dimensions, then the mean over the questions, rounded down. Each question weighs the same,
    whatever its number of dimensions.

    As in `overall_level`, a dimension that was not assessed counts as 1. A question the session
    never reached is None and counts as 1. With no dimension assessed in any question, the answer
    is None.
    """
    reached = [levels for levels in questions if levels]
    if not questions or all(level is None for levels in reached for level in levels):
        return None
    means = [
        Fraction(sum(1 if level is None else level for level in levels), len(levels))
        if levels
        else Fraction(1)
        for levels in questions
    ]
    return math.floor(sum(means) / len(means))
