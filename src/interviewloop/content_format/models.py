"""Models for problem.toml and rubric.toml."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

InterviewType = Literal["coding", "design", "case", "behavioural", "sql"]
# The job level a session practises for. It picks the rubric, and is not a rubric level.
JobLevel = Literal["mid", "senior"]
# Pyodide packages a problem's code may load. scripts/task.sh install fetches exactly these
# (tools/pyodide/packages.json) and the app serves them beside Pyodide.
PyodidePackage = Literal["duckdb", "pandas"]
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
NonEmpty = Annotated[str, Field(min_length=1)]
SpeechTerm = Annotated[str, Field(min_length=1, max_length=60, pattern=r"\S")]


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
    # Facts the candidate has to ask for. Only the interviewer holds them.
    facts: tuple[NonEmpty, ...] = ()
    stages: tuple[Stage, ...] = Field(min_length=1)
    hints: tuple[HintStep, ...] = ()
    reference_ranges: tuple[ReferenceRange, ...] = ()
    hidden_tests_stage: Identifier | None = None
    # Terms passed to speech to text as hints, such as names in the statement. Never shown.
    vocabulary: tuple[SpeechTerm, ...] = Field((), max_length=100)
    # The Pyodide packages the candidate's code and the problem tests import. Most need none.
    packages: tuple[PyodidePackage, ...] = ()

    @model_validator(mode="after")
    def _hidden_tests_stage_exists(self) -> Self:
        if self.hidden_tests_stage is not None and self.hidden_tests_stage not in {
            s.id for s in self.stages
        }:
            raise ValueError(f"hidden_tests_stage '{self.hidden_tests_stage}' is not a stage id")
        return self

    @field_validator("stages")
    @classmethod
    def _unique_stage_ids(cls, stages: tuple[Stage, ...]) -> tuple[Stage, ...]:
        ids = [s.id for s in stages]
        for sid in ids:
            if ids.count(sid) > 1:
                raise ValueError(f"duplicate stage id '{sid}'")
        return stages

    @field_validator("packages")
    @classmethod
    def _unique_packages(cls, packages: tuple[str, ...]) -> tuple[str, ...]:
        for name in packages:
            if packages.count(name) > 1:
                raise ValueError(f"package '{name}' is named twice")
        return packages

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
    # If the interview never reaches this stage, code sets the signal to not assessed.
    stage: Identifier | None = None
    # Code answers the signal from a named fact, and the model is never asked.
    computed: Literal["visible_tests_run"] | None = None


class Cap(_Strict):
    """After the level rule, a fact limits one dimension.

    Set exactly one condition: a hint at this level or above, or a hidden test
    pass rate below this fraction.
    """

    id: Identifier
    hint_level_at_least: int | None = Field(default=None, ge=1, le=3)
    hidden_pass_rate_below: float | None = Field(default=None, gt=0, le=1)
    dimension: Identifier
    max_level: int = Field(ge=1, le=4)

    @model_validator(mode="after")
    def _one_condition(self) -> Self:
        if (self.hint_level_at_least is None) == (self.hidden_pass_rate_below is None):
            raise ValueError("set exactly one of hint_level_at_least and hidden_pass_rate_below")
        return self


class Rubric(_Strict):
    id: Identifier
    problem_id: Identifier
    interview_type: InterviewType
    # A plain rubric.toml is the senior rubric, as every rubric was before job levels.
    job_level: JobLevel = "senior"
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


class Round(_Strict):
    """One interview of a role, with the one problem it uses for now."""

    name: NonEmpty
    problem: Identifier


class Role(_Strict):
    """A job a candidate practises for. The interviewer prompt is written from it."""

    id: Identifier
    title: NonEmpty
    version: NonEmpty
    # Who asks and what for, as in "You are {interviewer} interviewing a candidate for {position}."
    interviewer: NonEmpty
    position: NonEmpty
    # Each problem of the role has a rubric for every level offered.
    levels: tuple[JobLevel, ...] = Field(("senior",), min_length=1)
    rounds: tuple[Round, ...] = Field(min_length=1)

    @field_validator("levels")
    @classmethod
    def _levels_once(cls, levels: tuple[JobLevel, ...]) -> tuple[JobLevel, ...]:
        if len(set(levels)) != len(levels):
            raise ValueError("a level is named more than once")
        return levels

    @field_validator("rounds")
    @classmethod
    def _one_round_per_problem(cls, rounds: tuple[Round, ...]) -> tuple[Round, ...]:
        problems = [r.problem for r in rounds]
        for pid in problems:
            if problems.count(pid) > 1:
                raise ValueError(f"problem '{pid}' is named more than once")
        return rounds
