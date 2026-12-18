"""Models for problem.toml and rubric.toml."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

InterviewType = Literal["coding", "design"]
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
NonEmpty = Annotated[str, Field(min_length=1)]


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Stage(_Strict):
    id: Identifier
    name: NonEmpty
    minutes: int = Field(gt=0)
    goal: NonEmpty


class HintStep(_Strict):
    level: int = Field(ge=1, le=3)
    text: NonEmpty


class ReferenceRange(_Strict):
    """A range an estimate is compared with, for design problems."""

    label: NonEmpty
    low: float
    high: float
    unit: NonEmpty

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.low > self.high:
            raise ValueError(f"low ({self.low}) is above high ({self.high})")
        return self


class Problem(_Strict):
    """What the interviewer may see. It holds no rubric levels."""

    id: Identifier
    title: NonEmpty
    interview_type: InterviewType
    version: NonEmpty
    source: NonEmpty
    licence: NonEmpty
    statement: NonEmpty
    stages: tuple[Stage, ...] = Field(min_length=1)
    hints: tuple[HintStep, ...] = ()
    reference_ranges: tuple[ReferenceRange, ...] = ()

    @field_validator("stages")
    @classmethod
    def _unique_stage_ids(cls, stages: tuple[Stage, ...]) -> tuple[Stage, ...]:
        ids = [s.id for s in stages]
        for sid in ids:
            if ids.count(sid) > 1:
                raise ValueError(f"duplicate stage id '{sid}'")
        return stages

    @field_validator("hints")
    @classmethod
    def _hint_levels_rise(cls, hints: tuple[HintStep, ...]) -> tuple[HintStep, ...]:
        levels = [h.level for h in hints]
        if levels != sorted(set(levels)):
            raise ValueError("hint levels must be unique and in rising order")
        return hints


class Dimension(_Strict):
    id: Identifier
    name: NonEmpty


class Signal(_Strict):
    id: Identifier
    dimension: Identifier
    question: NonEmpty
    weight: Literal["core", "strong"]


class Cap(_Strict):
    """After the level rule, a hint at this level or above limits one dimension."""

    id: Identifier
    hint_level_at_least: int = Field(ge=1, le=3)
    dimension: Identifier
    max_level: int = Field(ge=1, le=4)


class Rubric(_Strict):
    id: Identifier
    problem_id: Identifier
    interview_type: InterviewType
    version: NonEmpty
    dimensions: tuple[Dimension, ...] = Field(min_length=1)
    signals: tuple[Signal, ...] = Field(min_length=1)
    caps: tuple[Cap, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        dimension_ids = [d.id for d in self.dimensions]
        for did in dimension_ids:
            if dimension_ids.count(did) > 1:
                raise ValueError(f"dimensions: duplicate id '{did}'")
        signal_ids = [s.id for s in self.signals]
        for sid in signal_ids:
            if signal_ids.count(sid) > 1:
                raise ValueError(f"signals: duplicate id '{sid}'")
        for i, signal in enumerate(self.signals):
            if signal.dimension not in dimension_ids:
                raise ValueError(f"signals.{i}.dimension: unknown dimension '{signal.dimension}'")
        for i, cap in enumerate(self.caps):
            if cap.dimension not in dimension_ids:
                raise ValueError(f"caps.{i}.dimension: unknown dimension '{cap.dimension}'")
        for did in dimension_ids:
            if not any(s.dimension == did and s.weight == "core" for s in self.signals):
                raise ValueError(f"dimensions: '{did}' has no core signal")
        return self
