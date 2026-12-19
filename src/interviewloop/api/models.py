"""Every request and response of the HTTP API. ``docs/api.md`` describes them.

The API never sends the rubric, a hint before it is given, or a stage goal.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from interviewloop.content_format import CandidateFiles, Problem
from interviewloop.content_format.models import InterviewType
from interviewloop.events import DeadlineMode, Event
from interviewloop.session import SessionState


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# -- what the browser sends --------------------------------------------------------------------


class CreateSession(_Model):
    problem_id: str


class TurnIn(_Model):
    text: str


class CodeIn(_Model):
    code: str
    language: str = "python"


class DiagramIn(_Model):
    scene: dict[str, JsonValue]


class IntegrityIn(_Model):
    signal: Literal["paste", "focus_loss"]
    chars: int | None = Field(default=None, ge=0)
    duration_ms: int | None = Field(default=None, ge=0)


class AdvanceIn(_Model):
    from_stage: str


class RescoreIn(_Model):
    model: str | None = None


class DisputeIn(_Model):
    reason: str = Field(min_length=1, max_length=2000)
    dimension_id: str | None = None


# -- what the server sends ---------------------------------------------------------------------


class StageOut(_Model):
    id: str
    name: str
    minutes: int


class ProblemOut(_Model):
    """What a candidate may see of a problem."""

    id: str
    title: str
    interview_type: InterviewType
    statement: str
    stages: list[StageOut]
    starter_code: str | None
    hidden_tests_stage: str | None

    @classmethod
    def of(cls, problem: Problem, files: CandidateFiles | None = None) -> "ProblemOut":
        return cls(
            id=problem.id,
            title=problem.title,
            interview_type=problem.interview_type,
            statement=problem.statement,
            stages=[StageOut(id=s.id, name=s.name, minutes=s.minutes) for s in problem.stages],
            starter_code=files.starter_code if files else None,
            hidden_tests_stage=problem.hidden_tests_stage,
        )


class TestSuiteOut(_Model):
    """A set of tests the browser runs in Pyodide, from the visible-tests or hidden-tests route."""

    __test__ = False  # not a pytest class

    suite: Literal["visible", "hidden"]
    language: str
    source: str


class StateOut(_Model):
    """Times are milliseconds since the session began, on the server's clock."""

    stage: str | None
    stage_ends_ms: int | None
    session_ends_ms: int | None
    elapsed_ms: int
    overrun_warning: bool
    hints_given: int
    hint_offer_open: bool
    hidden_tests_released: bool
    ended: bool
    deadline_mode: DeadlineMode
    grace_seconds: int

    @classmethod
    def of(
        cls, state: SessionState, elapsed_ms: int, deadline_mode: DeadlineMode, grace_seconds: int
    ) -> "StateOut":
        return cls(
            stage=state.stage,
            stage_ends_ms=state.stage_ends_ms,
            session_ends_ms=state.session_ends_ms,
            elapsed_ms=elapsed_ms,
            overrun_warning=state.overrun_warning,
            hints_given=state.hints_given,
            hint_offer_open=state.hint_offer_open,
            hidden_tests_released=state.hidden_tests_released,
            ended=state.ended,
            deadline_mode=deadline_mode,
            grace_seconds=grace_seconds,
        )


class EvaluationOut(_Model):
    status: Literal["not_started", "running", "evaluated", "failed"]
    evaluation_id: int | None
    models: list[str]
    created_at_ms: int | None
    attempts: int


class EvidenceOut(_Model):
    seq: int
    quote: str


class StrengthOut(_Model):
    text: str
    evidence: list[EvidenceOut]


class MissingSignal(_Model):
    id: str
    question: str


class SignalOut(_Model):
    id: str
    question: str
    answer: Literal["present", "absent", "not_assessed"]
    evidence: list[EvidenceOut]
    reason: str


class DimensionScore(_Model):
    id: str
    name: str
    level: int | None
    confidence: Literal["high", "low"]
    run_levels: list[int | None]
    why_not_higher: list[MissingSignal]
    caps_applied: list[str]
    signals: list[SignalOut]


class IntegrityOut(_Model):
    paste_count: int
    focus_loss_count: int


class Scorecard(_Model):
    status: Literal["evaluated"] = "evaluated"
    evaluation_id: int
    created_at_ms: int
    models: list[str]
    rubric_id: str
    rubric_version: str
    label: str
    dimensions: list[DimensionScore]
    unscored_strengths: list[StrengthOut]
    integrity: IntegrityOut


class ScorecardFailed(_Model):
    status: Literal["failed"] = "failed"
    evaluation_id: int
    created_at_ms: int
    label: str
    reasons: list[str]


class DisputeOut(_Model):
    id: int
    evaluation_id: int
    dimension_id: str | None
    reason: str
    created_at_ms: int


class NudgeOut(_Model):
    """The answer to a nudge. `offer` is the hint offer that was just written, or null."""

    offer: Event | None
    state: StateOut


class ProblemList(_Model):
    problems: list[ProblemOut]


class SessionOut(_Model):
    session_id: str
    problem: ProblemOut
    state: StateOut


class EventList(_Model):
    events: list[Event]


class Health(_Model):
    status: Literal["ok"] = "ok"


class ErrorDetail(_Model):
    code: str
    message: str


class ErrorBody(_Model):
    error: ErrorDetail


# -- the reply stream --------------------------------------------------------------------------
# One server-sent event for each frame. The event name is the frame's ``type``.


class Accepted(_Model):
    type: Literal["accepted"] = "accepted"
    event: Event


class Delta(_Model):
    type: Literal["delta"] = "delta"
    text: str


class InterviewerSaid(_Model):
    type: Literal["interviewer"] = "interviewer"
    event: Event


class HintOffered(_Model):
    type: Literal["hint_offered"] = "hint_offered"
    event: Event


class HintGiven(_Model):
    type: Literal["hint"] = "hint"
    event: Event


class Withheld(_Model):
    type: Literal["withheld"] = "withheld"
    event: Event
    reason: str


class ErrorFrame(_Model):
    type: Literal["error"] = "error"
    error: ErrorDetail


class Done(_Model):
    type: Literal["done"] = "done"
    state: StateOut


Frame = Annotated[
    Accepted | Delta | InterviewerSaid | HintOffered | HintGiven | Withheld | ErrorFrame | Done,
    Field(discriminator="type"),
]
FRAME_TYPES = (
    "accepted",
    "delta",
    "interviewer",
    "hint_offered",
    "hint",
    "withheld",
    "error",
    "done",
)
