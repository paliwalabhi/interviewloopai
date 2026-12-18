"""Combine three scoring runs. The middle level wins."""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from interviewloop.evaluator.levels import DimensionResult, RunResult

Confidence = Literal["high", "low"]


class DimensionOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    dimension_id: str
    level: int | None
    confidence: Confidence
    run_levels: tuple[int | None, ...]
    caps_applied: tuple[str, ...]
    missing_for_next: tuple[str, ...]


def combine_levels(levels: Sequence[int | None]) -> tuple[int | None, Confidence]:
    """Middle of three. Two or more not-assessed runs give not assessed. One gives
    the lower of the other two. Any difference between the runs means low confidence."""
    if len(levels) != 3:
        raise ValueError(f"combine needs exactly three runs, got {len(levels)}")
    assessed = sorted(level for level in levels if level is not None)
    confidence: Confidence = "high" if len(set(levels)) == 1 else "low"
    if len(assessed) <= 1:
        return None, confidence
    if len(assessed) == 2:
        return assessed[0], confidence
    return assessed[1], confidence


def combine(runs: Sequence[RunResult]) -> tuple[DimensionOutcome, ...]:
    if len(runs) != 3:
        raise ValueError(f"combine needs exactly three runs, got {len(runs)}")
    ids = [tuple(d.dimension_id for d in run.dimensions) for run in runs]
    if len(set(ids)) != 1:
        raise ValueError("the runs do not cover the same dimensions")
    outcomes: list[DimensionOutcome] = []
    for index, dimension_id in enumerate(ids[0]):
        results: list[DimensionResult] = [run.dimensions[index] for run in runs]
        level, confidence = combine_levels([r.level for r in results])
        chosen = next((r for r in results if r.level == level), results[0])
        outcomes.append(
            DimensionOutcome(
                dimension_id=dimension_id,
                level=level,
                confidence=confidence,
                run_levels=tuple(r.level for r in results),
                caps_applied=chosen.caps_applied if level is not None else (),
                missing_for_next=chosen.missing_for_next if level is not None else (),
            )
        )
    return tuple(outcomes)
