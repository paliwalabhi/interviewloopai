"""The session service. It is the only code that appends to the event log.

Every action first ends a session whose planned time is over, then checks the action against
the state rebuilt from the log. A refused action writes nothing. Time never changes a stage.
"""

import json
import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from interviewloop.content_format import JobLevel, Problem
from interviewloop.events import (
    CodeSnapshot,
    Diagram,
    Event,
    EventStore,
    Hint,
    IntegritySignal,
    NewEvent,
    PhaseEntered,
    PhaseReason,
    Probe,
    QuestionReason,
    QuestionStarted,
    SessionEnded,
    SessionId,
    SessionMeta,
    SessionMode,
    StatedNumber,
    TestOutcome,
    TestRun,
    Turn,
    TurnSource,
)
from interviewloop.session.clock import Clock
from interviewloop.session.questions import Question, current_question, split_questions
from interviewloop.session.state import (
    HINT_OFFER_TEXT,
    HINT_OFFER_TOPIC,
    REDIRECT_TOPIC,
    SessionState,
    awaited_hidden_runs,
    next_stage_id,
    session_state,
)

logger = logging.getLogger(__name__)

_Make = Callable[[int], NewEvent]

MAX_TURN_CHARS = 20_000
MAX_CODE_CHARS = 100_000
MAX_SCENE_BYTES = 1_000_000
MAX_FAILURES = 200
MAX_FAILURE_CHARS = 500
# The most questions one session asks. Each brings its own stages and minutes.
MAX_QUESTIONS = 5


@dataclass(frozen=True)
class SessionRecord:
    """One session as the history lists it."""

    session_id: SessionId
    meta: SessionMeta
    state: SessionState
    # The first event a replay lists (any but a stage entry), or None.
    replay_seq: int | None


class ActionRefused(ValueError):
    """The action is not allowed now. Nothing was written."""


class SessionClosedError(ActionRefused):
    """The interview is over."""


class UnknownProblemError(LookupError):
    """No problem has this id."""


class HiddenTestsLockedError(ActionRefused):
    """Hidden tests may be reported only after their stage has ended."""


@dataclass(frozen=True)
class NoMoreHints:
    """The hint ladder has no step left."""


class BrowserTestRun(BaseModel):
    """A test result the browser reports. The service marks it ``provenance = browser``."""

    model_config = ConfigDict(extra="forbid")

    suite: Literal["visible", "hidden"]
    code_seq: int = Field(ge=1)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    failures: list[str] = Field(default_factory=list)
    outcome: TestOutcome = "ran"


class SessionService:
    def __init__(
        self,
        store: EventStore,
        clock: Clock,
        problems: Mapping[str, Problem],
    ) -> None:
        self._store = store
        self._clock = clock
        self._problems = problems
        self._locks: dict[SessionId, threading.RLock] = {}
        self._metas: dict[SessionId, SessionMeta] = {}
        self._registry = threading.Lock()

    # -- reading ---------------------------------------------------------------------------

    def state(self, sid: SessionId) -> SessionState:
        """The state now, after ending a session whose planned time is over."""
        with self._lock(sid):
            return self._tick(sid)

    def tick(self, sid: SessionId) -> SessionState:
        return self.state(sid)

    def events(self, sid: SessionId, after: int = 0) -> list[Event]:
        return [e for e in self._store.read(sid) if e.seq > after]

    def meta(self, sid: SessionId) -> SessionMeta:
        return self._meta(sid)

    def history(self, limit: int, offset: int = 0) -> list[SessionRecord]:
        """Sessions newest first, each with its state now. A session whose problem is no longer
        loaded is left out, since its state cannot be worked out."""
        records: list[SessionRecord] = []
        for sid, meta in self._store.list_sessions(limit, offset):
            with self._registry:
                self._metas.setdefault(sid, meta)
            try:
                state = self.state(sid)
            except UnknownProblemError:
                logger.info("history skipped session_id=%s reason=unknown_problem", sid)
                continue
            replay = next(
                (e.seq for e in self._store.read(sid) if not isinstance(e.event, PhaseEntered)),
                None,
            )
            records.append(SessionRecord(sid, meta, state, replay))
        return records

    def elapsed_ms(self, sid: SessionId) -> int:
        """Milliseconds since the session began, on the server's clock."""
        return self._now(sid, self._store.read(sid))

    # -- starting and ending ---------------------------------------------------------------

    def start(
        self,
        problem_id: str | Sequence[str],
        mode: SessionMode = "text",
        retry_of: SessionId | None = None,
        job_level: JobLevel = "senior",
    ) -> SessionId:
        """Start a session. ``problem_id`` is one problem, or a list of them asked one after
        another as the session's questions."""
        ids = [problem_id] if isinstance(problem_id, str) else list(problem_id)
        if not ids:
            raise ActionRefused("a session needs at least one question")
        if len(ids) > MAX_QUESTIONS:
            raise ActionRefused(f"a session asks at most {MAX_QUESTIONS} questions")
        if len(set(ids)) != len(ids):
            raise ActionRefused("a problem can be a question only once in a session")
        problems: list[Problem] = []
        for pid in ids:
            found = self._problems.get(pid)
            if found is None:
                raise UnknownProblemError(pid)
            problems.append(found)
        problem = problems[0]
        now = self._clock.now_ms()
        meta = SessionMeta(
            problem_id=problem.id,
            interview_type=problem.interview_type,
            started_at=datetime.fromtimestamp(now / 1000, tz=UTC),
            mode=mode,
            retry_of=retry_of,
            job_level=job_level,
            problem_ids=tuple(ids) if len(ids) > 1 else None,
        )
        sid = self._store.create_session(meta)
        self._store.append(sid, PhaseEntered(at_ms=0, phase=problem.stages[0].id, reason="start"))
        logger.info(
            "started session session_id=%s problem=%s mode=%s job_level=%s questions=%d",
            sid,
            problem.id,
            mode,
            job_level,
            len(ids),
        )
        return sid

    def retry(self, sid: SessionId) -> SessionId:
        """A new session of the same questions, mode and job level, as another attempt at
        ``sid``."""
        meta = self._meta(sid)
        return self.start(meta.question_ids, meta.mode, retry_of=sid, job_level=meta.job_level)

    def questions(self, sid: SessionId) -> list[Question]:
        """The questions that have started, in order, each with its slice of the log."""
        return split_questions(self._store.read(sid), self._meta(sid).question_ids)

    def question(self, sid: SessionId, events: list[Event] | None = None) -> Question:
        """The question open now, or the last one after the end. ``events`` passed in are used as
        they are, so they may hold words not written yet."""
        log = self._store.read(sid) if events is None else events
        return current_question(log, self._meta(sid).question_ids)

    def problem_of(self, sid: SessionId, index: int | None = None) -> Problem:
        """The problem of question ``index``, or of the question open now."""
        ids = self._meta(sid).question_ids
        if index is None:
            index = self.question(sid).index
        if not 0 <= index < len(ids):
            raise ActionRefused("the session has no such question")
        problem = self._problems.get(ids[index])
        if problem is None:
            raise UnknownProblemError(ids[index])
        return problem

    def logged(self) -> list[tuple[SessionId, SessionMeta, list[Event]]]:
        """Every session with its log, newest first. For the export."""
        out: list[tuple[SessionId, SessionMeta, list[Event]]] = []
        page = 200
        offset = 0
        while True:
            listed = self._store.list_sessions(page, offset)
            out.extend((sid, meta, self._store.read(sid)) for sid, meta in listed)
            if len(listed) < page:
                return out
            offset += page

    def end(self, sid: SessionId) -> SessionState:
        """End the interview. A second call changes nothing."""
        with self._lock(sid):
            state = self._tick(sid)
            if not state.ended:
                self._append(sid, lambda at: SessionEnded(at_ms=at, reason="candidate"))
            return self._state_now(sid)

    def advance(self, sid: SessionId, from_stage: str) -> SessionState:
        """Move to the next stage, if the session is still in ``from_stage``.

        A repeat of the same request finds the session already moved on and does nothing.
        """
        with self._lock(sid):
            state = self._tick(sid)
            if state.ended or state.stage != from_stage:
                return state
            problem = self._problem(sid)
            target = next_stage_id(problem, from_stage)
            if target is None:
                if state.question_index + 1 < state.question_count:
                    raise ActionRefused(
                        "this is the last stage of this question; move to the next question instead"
                    )
                raise ActionRefused("this is the last stage; end the interview instead")
            self._append(sid, _enter(target, "candidate"))
            return self._state_now(sid)

    def next_question(self, sid: SessionId, from_question: int) -> SessionState:
        """Start the next question, if question ``from_question`` is still the one open.

        A repeat of the same request finds the session already moved on and does nothing.
        """
        with self._lock(sid):
            state = self._tick(sid)
            if state.ended or state.question_index != from_question:
                return state
            if from_question + 1 >= state.question_count:
                raise ActionRefused("this is the last question; end the interview instead")
            self._start_question(sid, from_question + 1, "candidate")
            return self._state_now(sid)

    def enter_stage(self, sid: SessionId, target: str) -> list[Event]:
        """Record that the conversation has reached ``target``.

        Only forward. Every stage up to ``target`` is recorded, so skipping one does not turn its
        signals into "not assessed". The same, an earlier or an unknown stage writes nothing.
        """
        with self._lock(sid):
            state = self._tick(sid)
            _require_open(state)
            ids = [s.id for s in self._problem(sid).stages]
            if state.stage not in ids or target not in ids:
                return []
            passed = ids[ids.index(state.stage) + 1 : ids.index(target) + 1]
            return [self._append(sid, _enter(stage, "interviewer")) for stage in passed]

    # -- what the candidate does -----------------------------------------------------------

    def candidate_turn(self, sid: SessionId, text: str, source: TurnSource = "typed") -> Event:
        text = _check_text(text, MAX_TURN_CHARS, "turn")
        return self._write(
            sid, lambda at: Turn(at_ms=at, speaker="candidate", text=text, source=source)
        )

    def correct(self, sid: SessionId, seq: int, text: str) -> Event:
        """Replace the words of the candidate turn ``seq``, while the interview is open.

        Both turns stay in the log. Only a candidate's own turn can be corrected, never the
        interviewer's or another correction.
        """
        text = _check_text(text, MAX_TURN_CHARS, "correction")
        with self._lock(sid):
            _require_open(self._tick(sid))
            target = next((e for e in self._store.read(sid) if e.seq == seq), None)
            body = target.event if target is not None else None
            if not (
                isinstance(body, Turn) and body.speaker == "candidate" and body.corrects is None
            ):
                raise ActionRefused("only a turn the candidate said can be corrected")
            return self._append(
                sid, lambda at: Turn(at_ms=at, speaker="candidate", text=text, corrects=seq)
            )

    def code_snapshot(self, sid: SessionId, code: str, language: str = "python") -> Event:
        if len(code) > MAX_CODE_CHARS:
            raise ActionRefused(f"code is longer than {MAX_CODE_CHARS} characters")
        return self._write(sid, lambda at: CodeSnapshot(at_ms=at, language=language, code=code))

    def test_run(self, sid: SessionId, run: BrowserTestRun) -> Event:
        if len(run.failures) > MAX_FAILURES or any(
            len(f) > MAX_FAILURE_CHARS for f in run.failures
        ):
            raise ActionRefused("too many or too long failure messages")

        def check(events: list[Event], state: SessionState, question: Question) -> None:
            snapshot = next(
                (e for e in events if e.seq == run.code_seq and isinstance(e.event, CodeSnapshot)),
                None,
            )
            if snapshot is None:
                raise ActionRefused("code_seq is not a code snapshot of this session")
            if not any(e.seq == run.code_seq for e in question.events):
                raise ActionRefused("code_seq is not a code snapshot of this question")
            if run.suite == "hidden" and not state.hidden_tests_released:
                raise HiddenTestsLockedError("hidden tests are not released yet")

        def make(at: int) -> NewEvent:
            return TestRun(
                at_ms=at,
                suite=run.suite,
                code_seq=run.code_seq,
                passed=run.passed,
                failed=run.failed,
                failures=run.failures,
                provenance="browser",
                outcome=run.outcome,
            )

        with self._lock(sid):
            state = self._tick(sid)
            events = self._store.read(sid)
            questions = split_questions(events, self._meta(sid).question_ids)
            # A finished question, and so an ended session, takes one more thing: the hidden run
            # on its last code.
            awaited = awaited_hidden_runs(
                questions, [self._problems_of(sid)[q.index] for q in questions]
            )
            if run.suite == "hidden" and run.code_seq in awaited:
                return self._append(sid, make)
            _require_open(state)
            check(events, state, questions[-1])
            return self._append(sid, make)

    def diagram(self, sid: SessionId, scene: dict[str, JsonValue]) -> Event:
        if len(json.dumps(scene).encode()) > MAX_SCENE_BYTES:
            raise ActionRefused("the drawing is larger than 1 MB")
        return self._write(sid, lambda at: Diagram(at_ms=at, scene=scene))

    def integrity(
        self,
        sid: SessionId,
        signal: Literal["paste", "focus_loss"],
        chars: int | None = None,
        duration_ms: int | None = None,
    ) -> Event:
        return self._write(
            sid,
            lambda at: IntegritySignal(
                at_ms=at, signal=signal, chars=chars, duration_ms=duration_ms
            ),
        )

    # -- what the interviewer does ---------------------------------------------------------

    def interviewer_turn(self, sid: SessionId, text: str) -> Event:
        text = _check_text(text, MAX_TURN_CHARS, "turn")
        return self._write(sid, lambda at: Turn(at_ms=at, speaker="interviewer", text=text))

    def redirect(self, sid: SessionId, text: str) -> Event:
        """Record a question, asked aloud, that points the candidate back to the statement."""
        text = _check_text(text, MAX_TURN_CHARS, "redirect")
        return self._write(sid, lambda at: Probe(at_ms=at, topic=REDIRECT_TOPIC, text=text))

    def stated_number(self, sid: SessionId, label: str, value: float, unit: str) -> Event:
        return self._write(
            sid, lambda at: StatedNumber(at_ms=at, label=label, value=value, unit=unit)
        )

    def offer_hint(self, sid: SessionId) -> Event | NoMoreHints:
        """Record the offer of a hint. No hint is given until the candidate accepts."""
        with self._lock(sid):
            state = self._tick(sid)
            _require_open(state)
            if state.hint_offer_open:
                raise ActionRefused("a hint is already on offer")
            if self._next_hint(sid, state) is None:
                return NoMoreHints()
            return self._append(
                sid, lambda at: Probe(at_ms=at, topic=HINT_OFFER_TOPIC, text=HINT_OFFER_TEXT)
            )

    def give_hint(self, sid: SessionId) -> Event | NoMoreHints:
        """Record the next step of the hint ladder, word for word from the problem file."""
        with self._lock(sid):
            state = self._tick(sid)
            _require_open(state)
            step = self._next_hint(sid, state)
            if step is None:
                return NoMoreHints()
            level, text = step
            return self._append(sid, lambda at: Hint(at_ms=at, level=level, text=text))

    # -- inside ----------------------------------------------------------------------------

    def _lock(self, sid: SessionId) -> threading.RLock:
        with self._registry:
            return self._locks.setdefault(sid, threading.RLock())

    def _meta(self, sid: SessionId) -> SessionMeta:
        """A session's metadata never changes, so it is read once."""
        meta = self._metas.get(sid)
        if meta is None:
            meta = self._metas[sid] = self._store.get_meta(sid)
        return meta

    def _problems_of(self, sid: SessionId) -> list[Problem]:
        """Every question's problem, in order."""
        problems: list[Problem] = []
        for pid in self._meta(sid).question_ids:
            problem = self._problems.get(pid)
            if problem is None:
                raise UnknownProblemError(pid)
            problems.append(problem)
        return problems

    def _problem(self, sid: SessionId) -> Problem:
        """The problem of the question open now."""
        return self._problems_of(sid)[self.question(sid).index]

    def _next_hint(self, sid: SessionId, state: SessionState) -> tuple[int, str] | None:
        level = state.hints_given + 1
        for step in self._problem(sid).hints:
            if step.level == level:
                return step.level, step.text
        return None

    def _now(self, sid: SessionId, events: list[Event]) -> int:
        """Milliseconds since the session began, never earlier than the last event."""
        started = int(self._meta(sid).started_at.timestamp() * 1000)
        last = events[-1].event.at_ms if events else 0
        return max(self._clock.now_ms() - started, last)

    def _state_now(self, sid: SessionId) -> SessionState:
        events = self._store.read(sid)
        return session_state(events, self._problems_of(sid), self._now(sid, events))

    def _tick(self, sid: SessionId) -> SessionState:
        """Start the next question once the open one's time is over, and end a session whose
        planned time is over, each at that time. Then return the state."""
        state = self._state_now(sid)
        while state.next_question_due:
            self._start_question(sid, state.question_index + 1, "timer", state.question_ends_ms)
            state = self._state_now(sid)
        if not state.end_due:
            return state
        self._append(
            sid,
            lambda at: SessionEnded(at_ms=at, reason="timer"),
            at_ms=state.session_ends_ms,
        )
        return self._state_now(sid)

    def _start_question(
        self, sid: SessionId, index: int, reason: QuestionReason, at_ms: int | None = None
    ) -> None:
        problem = self._problems_of(sid)[index]
        started = self._append(
            sid,
            lambda at: QuestionStarted(at_ms=at, index=index, problem_id=problem.id, reason=reason),
            at_ms=at_ms,
        )
        self._append(sid, _enter(problem.stages[0].id, "start"), at_ms=started.event.at_ms)
        logger.info(
            "question started session_id=%s index=%d problem=%s reason=%s",
            sid,
            index,
            problem.id,
            reason,
        )

    def _append(
        self,
        sid: SessionId,
        make: _Make,
        at_ms: int | None = None,
    ) -> Event:
        events = self._store.read(sid)
        last = events[-1].event.at_ms if events else 0
        at = max(at_ms if at_ms is not None else self._now(sid, events), last)
        return self._store.append(sid, make(at))

    def _write(self, sid: SessionId, make: _Make) -> Event:
        with self._lock(sid):
            _require_open(self._tick(sid))
            return self._append(sid, make)


def _enter(stage: str, reason: PhaseReason) -> _Make:
    def make(at: int) -> NewEvent:
        return PhaseEntered(at_ms=at, phase=stage, reason=reason)

    return make


def _require_open(state: SessionState) -> None:
    if state.ended:
        raise SessionClosedError("the interview is over")


def _check_text(text: str, limit: int, what: str) -> str:
    text = text.strip()
    if not text:
        raise ActionRefused(f"a {what} cannot be empty")
    if len(text) > limit:
        raise ActionRefused(f"a {what} is longer than {limit} characters")
    return text
