"""Event types for the session log.

A session is one append-only list of numbered events. Each event has a ``kind``
and a time in milliseconds since the session started. The store assigns the
number (``seq``) when it appends.
"""

from datetime import datetime
from typing import Annotated, ClassVar, Literal, NewType

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from interviewloop.content_format.models import InterviewType, JobLevel

SessionId = NewType("SessionId", str)

Speaker = Literal["candidate", "interviewer"]
TurnSource = Literal["typed", "speech"]
SessionMode = Literal["text", "voice"]
Provenance = Literal["browser", "imported"]
PhaseReason = Literal["start", "timer", "candidate", "interviewer"]
TestOutcome = Literal["ran", "load_error", "timeout"]
EndReason = Literal["timer", "candidate"]
QuestionReason = Literal["timer", "candidate"]
DeadlineMode = Literal["auto", "grace", "warn"]


class _Body(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    at_ms: int = Field(ge=0)


class Turn(_Body):
    kind: Literal["turn"] = "turn"
    speaker: Speaker
    text: str
    # How the words arrived. Turns saved before spoken interviews are typed.
    source: TurnSource = "typed"
    # The seq of the candidate turn whose words this one replaces. Readers see the corrected turn
    # with these words (see `apply_corrections`), and both stay in the log.
    corrects: int | None = Field(default=None, ge=1)


class CodeSnapshot(_Body):
    kind: Literal["code_snapshot"] = "code_snapshot"
    language: str
    code: str


class TestRun(_Body):
    """A test result reported by the browser. It can be faked, so keep ``provenance``.

    ``code_seq`` is the ``seq`` of the code snapshot the tests ran against. ``outcome`` says
    whether the tests ran, or the code did not load or was stopped at the time limit.
    """

    __test__: ClassVar[bool] = False

    kind: Literal["test_run"] = "test_run"
    suite: Literal["visible", "hidden"]
    code_seq: int = Field(ge=1)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    failures: list[str] = Field(default_factory=list)
    provenance: Provenance
    # Runs saved before this field have none. A load error among them counted no test.
    outcome: TestOutcome = "ran"


class Diagram(_Body):
    kind: Literal["diagram"] = "diagram"
    scene: dict[str, JsonValue]


class Hint(_Body):
    kind: Literal["hint"] = "hint"
    level: int = Field(ge=1, le=3)
    text: str


class PhaseEntered(_Body):
    kind: Literal["phase_entered"] = "phase_entered"
    phase: str
    reason: PhaseReason | None = None


class SessionEnded(_Body):
    """The interview is over. Nothing is written after this event."""

    kind: Literal["session_ended"] = "session_ended"
    reason: EndReason


class QuestionStarted(_Body):
    """The next question of a session with several. Its first stage follows as `phase_entered`.

    The first question has no such event: it starts with the session. ``index`` counts from 0, so
    the second question is 1.
    """

    kind: Literal["question_started"] = "question_started"
    index: int = Field(ge=1)
    problem_id: str
    reason: QuestionReason


class Probe(_Body):
    kind: Literal["probe"] = "probe"
    topic: str
    text: str


class StatedNumber(_Body):
    kind: Literal["stated_number"] = "stated_number"
    label: str
    value: float
    unit: str


class IntegritySignal(_Body):
    """Paste and focus loss are recorded and shown, never scored."""

    kind: Literal["integrity_signal"] = "integrity_signal"
    signal: Literal["paste", "focus_loss"]
    chars: int | None = Field(default=None, ge=0)
    duration_ms: int | None = Field(default=None, ge=0)


NewEvent = Annotated[
    Turn
    | CodeSnapshot
    | TestRun
    | Diagram
    | Hint
    | PhaseEntered
    | SessionEnded
    | QuestionStarted
    | Probe
    | StatedNumber
    | IntegritySignal,
    Field(discriminator="kind"),
]


class Event(BaseModel):
    """An event the store has numbered."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    seq: int = Field(ge=1)
    event: NewEvent


class SessionMeta(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # The first question's problem. A session with one question has only this.
    problem_id: str
    interview_type: InterviewType
    started_at: datetime
    # Sessions saved before spoken interviews are text.
    mode: SessionMode = "text"
    # The session this one tries again, by "Try again". Older sessions have none.
    retry_of: str | None = None
    # The job level it practises for, which picks the rubric. Older sessions are senior.
    job_level: JobLevel = "senior"
    # Sessions from before the planned end was the only clock rule recorded these. Nothing reads
    # them now; they stay so that those sessions still load.
    deadline_mode: DeadlineMode = "auto"
    grace_seconds: int = Field(default=60, ge=0)
    # Every question's problem, in order, when the session has more than one. The first is
    # `problem_id`. Sessions with one question, and every session saved before questions, have
    # None.
    problem_ids: tuple[str, ...] | None = None

    @model_validator(mode="after")
    def _questions_start_with_the_problem(self) -> "SessionMeta":
        ids = self.problem_ids
        if ids is not None:
            if len(ids) < 2 or ids[0] != self.problem_id:
                raise ValueError("problem_ids lists two or more questions, starting at problem_id")
            if len(set(ids)) != len(ids):
                raise ValueError("a problem is a question once in a session")
        return self

    @property
    def question_ids(self) -> tuple[str, ...]:
        """Every question's problem, in order. One for most sessions."""
        return self.problem_ids if self.problem_ids is not None else (self.problem_id,)
