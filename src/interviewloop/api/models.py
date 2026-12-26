"""Every request and response of the HTTP API. ``docs/api.md`` describes them.

The API never sends the rubric, a hint before it is given, or a stage goal.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from interviewloop.content_format import CandidateFiles, JobLevel, Problem, Role
from interviewloop.content_format.models import InterviewType
from interviewloop.events import Event, SessionMode
from interviewloop.session import SessionState


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# -- what the browser sends --------------------------------------------------------------------


class CreateSession(_Model):
    """One problem, or several asked one after another as the session's questions. Send
    `problem_id` or `problem_ids`, not both."""

    problem_id: str | None = None
    problem_ids: list[str] | None = Field(default=None, min_length=1)
    mode: SessionMode = "text"
    job_level: JobLevel = "senior"

    @model_validator(mode="after")
    def _one_way_to_name_problems(self) -> "CreateSession":
        if (self.problem_id is None) == (self.problem_ids is None):
            raise ValueError("send problem_id or problem_ids, not both")
        return self

    @property
    def ids(self) -> list[str]:
        """The problems, in the order they are asked."""
        if self.problem_ids is not None:
            return self.problem_ids
        return [] if self.problem_id is None else [self.problem_id]


class CorrectionIn(_Model):
    """New words for an earlier turn of the candidate's."""

    seq: int = Field(ge=1)
    text: str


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


class NextQuestionIn(_Model):
    """The index of the question the candidate is leaving, from 0."""

    from_question: int = Field(ge=0)


class RescoreIn(_Model):
    model: str | None = None


class DisputeIn(_Model):
    reason: str = Field(min_length=1, max_length=2000)
    dimension_id: str | None = None
    # In a session with several questions, the question the dimension belongs to, from 0.
    question: int | None = Field(default=None, ge=0)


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
    # Pyodide packages the browser loads before it runs the code or the tests.
    packages: list[str]
    # The tables and rows an SQL problem's query runs on, as SQL. None for other round types.
    data_sql: str | None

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
            packages=list(problem.packages),
            data_sql=files.data_sql if files else None,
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
    hints_given: int
    hint_offer_open: bool
    hidden_tests_released: bool
    ended: bool
    # The question open now, from 0, and how many the session asks. Stages, hints and hidden
    # tests above are that question's.
    question_index: int = 0
    question_count: int = 1
    # When the open question's time is over. The next question then starts by itself.
    question_ends_ms: int | None = None

    @classmethod
    def of(cls, state: SessionState, elapsed_ms: int) -> "StateOut":
        return cls(
            stage=state.stage,
            stage_ends_ms=state.stage_ends_ms,
            session_ends_ms=state.session_ends_ms,
            elapsed_ms=elapsed_ms,
            hints_given=state.hints_given,
            hint_offer_open=state.hint_offer_open,
            hidden_tests_released=state.hidden_tests_released,
            ended=state.ended,
            question_index=state.question_index,
            question_count=state.question_count,
            question_ends_ms=state.question_ends_ms,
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
    # The candidate corrected the words of this turn during the interview.
    corrected: bool = False


class RedirectOut(_Model):
    """A question asked aloud that pointed the candidate back to the statement."""

    seq: int
    text: str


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


class HiddenRan(_Model):
    status: Literal["ran"] = "ran"
    passed: int
    failed: int


class HiddenNotCounted(_Model):
    """`load_error` and `timeout` count as every hidden test failed. `not_run` is no result, so
    no test cap applied. `not_used` is a round whose rubric has no hidden-test cap."""

    status: Literal["load_error", "timeout", "not_run", "not_used"]


# What the scoring saw of the hidden tests on the final code.
HiddenTests = HiddenRan | HiddenNotCounted


class OverallScore(_Model):
    level: int | None
    areas_reached: int
    areas: int


class QuestionScore(_Model):
    """One question of a session with several, scored with its own rubric."""

    index: int
    problem_id: str
    title: str
    # False for a question the session never reached. It has no rubric, levels or signals.
    reached: bool
    rubric_id: str | None
    rubric_version: str | None
    overall: OverallScore
    dimensions: list[DimensionScore]
    unscored_strengths: list[StrengthOut]
    hidden_tests: HiddenTests | None = None
    # As in `Scorecard`.
    wording_from_version: str | None = None


class Scorecard(_Model):
    """With several questions, `questions` holds one score for each, `overall` covers them all,
    `rubric_id`, `rubric_version`, `dimensions` and `unscored_strengths` are empty, and
    `hidden_tests` is null."""

    status: Literal["evaluated"] = "evaluated"
    evaluation_id: int
    created_at_ms: int
    models: list[str]
    rubric_id: str
    rubric_version: str
    label: str
    overall: OverallScore
    dimensions: list[DimensionScore]
    unscored_strengths: list[StrengthOut]
    integrity: IntegrityOut
    redirects: list[RedirectOut]
    questions: list[QuestionScore] = Field(default_factory=list)
    hidden_tests: HiddenTests | None = None
    # The installed rubric version whose names and questions are shown, when the evaluation was
    # scored with another version and kept no copy of it. None when the wording is its own.
    wording_from_version: str | None = None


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


class RoundOut(_Model):
    name: str
    problem_id: str


class RoleOut(_Model):
    """A role and its rounds, each naming the problem it uses."""

    id: str
    title: str
    levels: list[JobLevel]
    rounds: list[RoundOut]

    @classmethod
    def of(cls, role: Role) -> "RoleOut":
        return cls(
            id=role.id,
            title=role.title,
            levels=list(role.levels),
            rounds=[RoundOut(name=r.name, problem_id=r.problem) for r in role.rounds],
        )


class RoleList(_Model):
    roles: list[RoleOut]


class QuestionOut(_Model):
    """One question of a session: which problem it asks."""

    index: int
    problem_id: str
    title: str
    interview_type: InterviewType


class SessionOut(_Model):
    """`problem` is the problem of the question open now, or of the last one after the end."""

    session_id: str
    problem: ProblemOut
    state: StateOut
    mode: SessionMode = "text"
    job_level: JobLevel = "senior"
    # Every question of the session, in order. One for most sessions.
    questions: list[QuestionOut] = Field(default_factory=list)


class SessionSummary(_Model):
    """One past interview, as the history page lists it."""

    session_id: str
    problem_id: str
    problem_title: str
    started_at: datetime
    mode: SessionMode
    ended: bool
    # None when the server has no scoring.
    evaluation: Literal["not_started", "running", "evaluated", "failed"] | None
    # The first event the replay lists, or None when there is nothing to replay yet.
    replay_seq: int | None
    # The session this one tries again, or None for a first attempt.
    retry_of: str | None
    job_level: JobLevel
    # How many questions the session asks. `problem_id` and `problem_title` are the first one's.
    question_count: int = 1


class SessionList(_Model):
    sessions: list[SessionSummary]
    # Where the next page starts, or None on the last page.
    next_offset: int | None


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


# -- the voice socket (api.md, "Voice") ---------------------------------------------------------

SayKindOut = Literal[
    "reply", "go_on", "take_your_time", "ask", "cut_in", "five_minutes", "hint_offer"
]


class MuteIn(_Model):
    type: Literal["mute"]


class UnmuteIn(_Model):
    type: Literal["unmute"]


class PlayedIn(_Model):
    type: Literal["played"]
    utterance_id: int = Field(ge=1)
    ms: int = Field(ge=0)
    done: bool


class TalkedOverIn(_Model):
    type: Literal["talked_over"]
    utterance_id: int = Field(ge=1)
    ms: int = Field(ge=0)
    level: float | None = Field(default=None, ge=0)
    """The loudest microphone level that stopped the line. Only logged."""


VoiceIn = Annotated[MuteIn | UnmuteIn | PlayedIn | TalkedOverIn, Field(discriminator="type")]


class VoiceReady(_Model):
    type: Literal["ready"] = "ready"


class Caption(_Model):
    type: Literal["caption"] = "caption"
    text: str
    final: bool


class SayOut(_Model):
    type: Literal["say"] = "say"
    utterance_id: int
    text: str
    kind: SayKindOut


class StopOut(_Model):
    type: Literal["stop"] = "stop"
    utterance_id: int


class EventOut(_Model):
    type: Literal["event"] = "event"
    event: Event


class StateFrame(_Model):
    type: Literal["state"] = "state"
    state: StateOut


class FallbackOut(_Model):
    type: Literal["fallback"] = "fallback"
    reason: str


VoiceOut = Annotated[
    VoiceReady | Caption | SayOut | StopOut | EventOut | StateFrame | FallbackOut,
    Field(discriminator="type"),
]
VOICE_FRAME_TYPES = (
    "mute",
    "unmute",
    "played",
    "talked_over",
    "ready",
    "caption",
    "say",
    "stop",
    "event",
    "state",
    "fallback",
)


# -- feedback and the export -------------------------------------------------------------------


class FeedbackIn(_Model):
    rating: int = Field(ge=1, le=5)
    text: str = Field(max_length=5000)


class FeedbackOut(_Model):
    id: int
    rating: int
    text: str
    created_at_ms: int


class ExportDispute(_Model):
    dimension_id: str | None
    reason: str
    created_at_ms: int


class ExportTurn(_Model):
    seq: int
    speaker: Literal["candidate", "interviewer"]
    text: str


class ExportSession(_Model):
    session_id: str
    problem_id: str
    started_at: datetime
    mode: SessionMode
    job_level: JobLevel
    retry_of: str | None
    ended: bool
    evaluation: Literal["evaluated", "failed"] | None
    # The level of each dimension in the latest evaluation, when it was evaluated. With several
    # questions each key is "<problem id>/<dimension id>".
    levels: dict[str, int | None]
    disputes: list[ExportDispute]
    feedback: list[FeedbackOut]
    # Only when the tester asked for it.
    transcript: list[ExportTurn] | None
    # Every question's problem, in order, when the session asks more than one. Else empty.
    problem_ids: list[str] = Field(default_factory=list)


class ExportOut(_Model):
    format: Literal["interviewloop-export"] = "interviewloop-export"
    version: Literal[1] = 1
    exported_at: datetime
    transcripts_included: bool
    sessions: list[ExportSession]
