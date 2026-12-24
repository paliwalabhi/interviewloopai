"""A session that asks several questions, one after another."""

from pathlib import Path

import pytest
from helpers import START_MS, numbered, problem

from interviewloop.events import (
    CodeSnapshot,
    EventStore,
    Hint,
    PhaseEntered,
    QuestionStarted,
    SessionEnded,
    SessionId,
    TestRun,
    Turn,
)
from interviewloop.interviewer.context import turn_context
from interviewloop.session import (
    ActionRefused,
    BrowserTestRun,
    FakeClock,
    NoMoreHints,
    SessionClosedError,
    SessionService,
    UnknownProblemError,
    split_questions,
)

CODING = problem("token-budget").model_copy(update={"hidden_tests_stage": "test"})
DESIGN = problem("shared-case")
PROBLEMS = {CODING.id: CODING, DESIGN.id: DESIGN}
MIN = 60_000
CODING_MS = sum(s.minutes for s in CODING.stages) * MIN
DESIGN_MS = sum(s.minutes for s in DESIGN.stages) * MIN
BOTH = ["token-budget", "shared-case"]


class Rig:
    def __init__(self, tmp_path: Path) -> None:
        self.store = EventStore(tmp_path / "events.db")
        self.clock = FakeClock(START_MS)
        self.service = SessionService(self.store, self.clock, PROBLEMS)

    def at(self, ms: int) -> None:
        """Move the clock to ``ms`` after the session started. Only forward."""
        self.clock.advance(START_MS + ms - self.clock.now_ms())

    def kinds(self, sid: SessionId) -> list[str]:
        return [e.event.kind for e in self.store.read(sid)]


@pytest.fixture
def rig(tmp_path: Path) -> Rig:
    return Rig(tmp_path)


def test_a_session_of_two_questions_opens_on_the_first_with_the_time_of_both(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    meta = rig.service.meta(sid)
    state = rig.service.state(sid)
    assert meta.problem_id == "token-budget"
    assert meta.problem_ids == ("token-budget", "shared-case")
    assert meta.question_ids == ("token-budget", "shared-case")
    assert (state.question_index, state.question_count) == (0, 2)
    assert state.stage == CODING.stages[0].id
    assert state.question_ends_ms == CODING_MS
    assert state.session_ends_ms == CODING_MS + DESIGN_MS
    # The first question starts with the session, as a session of one question does.
    assert rig.kinds(sid) == ["phase_entered"]


def test_a_session_of_one_question_keeps_its_metadata_and_log_as_before(rig: Rig) -> None:
    sid = rig.service.start("token-budget")
    meta = rig.service.meta(sid)
    state = rig.service.state(sid)
    assert meta.problem_ids is None
    assert meta.question_ids == ("token-budget",)
    assert (state.question_index, state.question_count) == (0, 1)
    assert state.question_ends_ms == state.session_ends_ms == CODING_MS
    assert rig.kinds(sid) == ["phase_entered"]


def test_moving_on_starts_the_next_question_at_its_first_stage(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.at(10 * MIN)
    state = rig.service.next_question(sid, 0)
    events = rig.store.read(sid)
    assert events[-2].event == QuestionStarted(
        at_ms=10 * MIN, index=1, problem_id="shared-case", reason="candidate"
    )
    assert events[-1].event == PhaseEntered(
        at_ms=10 * MIN, phase=DESIGN.stages[0].id, reason="start"
    )
    assert (state.question_index, state.stage) == (1, DESIGN.stages[0].id)
    assert state.question_ends_ms == state.session_ends_ms == 10 * MIN + DESIGN_MS
    assert not state.ended


def test_moving_on_again_from_the_same_question_does_nothing(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.service.next_question(sid, 0)
    before = rig.kinds(sid)
    state = rig.service.next_question(sid, 0)
    assert rig.kinds(sid) == before
    assert state.question_index == 1


def test_the_last_question_cannot_move_on(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.service.next_question(sid, 0)
    with pytest.raises(ActionRefused, match="last question"):
        rig.service.next_question(sid, 1)
    one = rig.service.start("token-budget")
    with pytest.raises(ActionRefused, match="last question"):
        rig.service.next_question(one, 0)


def test_the_last_stage_of_a_question_says_to_move_on(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    ids = [s.id for s in CODING.stages]
    rig.service.enter_stage(sid, ids[-1])
    with pytest.raises(ActionRefused, match="next question"):
        rig.service.advance(sid, ids[-1])


def test_the_timer_moves_to_the_next_question_and_then_ends_the_session(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.at(CODING_MS + 3 * MIN)
    state = rig.service.state(sid)
    started = [e.event for e in rig.store.read(sid) if isinstance(e.event, QuestionStarted)]
    assert started == [
        QuestionStarted(at_ms=CODING_MS, index=1, problem_id="shared-case", reason="timer")
    ]
    assert (state.question_index, state.ended) == (1, False)
    rig.at(CODING_MS + DESIGN_MS + 1)
    state = rig.service.state(sid)
    assert state.ended
    assert rig.store.read(sid)[-1].event == SessionEnded(
        at_ms=CODING_MS + DESIGN_MS, reason="timer"
    )


def test_a_server_away_past_every_question_records_each_at_its_planned_time(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.at(CODING_MS + DESIGN_MS + 30 * MIN)
    assert rig.service.state(sid).ended
    assert rig.kinds(sid) == [
        "phase_entered",
        "question_started",
        "phase_entered",
        "session_ended",
    ]
    assert rig.store.read(sid)[-1].event.at_ms == CODING_MS + DESIGN_MS


def test_leaving_a_question_early_moves_the_planned_end_earlier(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.at(5 * MIN)
    state = rig.service.next_question(sid, 0)
    assert state.session_ends_ms == 5 * MIN + DESIGN_MS


def test_hints_and_stages_are_counted_for_each_question(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.service.give_hint(sid)
    assert rig.service.state(sid).hints_given == 1
    rig.at(3 * MIN)
    state = rig.service.next_question(sid, 0)
    assert state.hints_given == 0
    rig.at(6 * MIN)
    hint = rig.service.give_hint(sid)
    assert not isinstance(hint, NoMoreHints)
    assert isinstance(hint.event, Hint)
    assert (hint.event.level, hint.event.text) == (1, DESIGN.hints[0].text)
    rig.service.enter_stage(sid, DESIGN.stages[1].id)
    assert rig.service.state(sid).stage == DESIGN.stages[1].id


def test_a_finished_coding_question_takes_one_hidden_run_on_its_last_code(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.service.code_snapshot(sid, "first = 1\n")
    last = rig.service.code_snapshot(sid, "def fit_messages(): ...\n")
    rig.service.next_question(sid, 0)
    run = BrowserTestRun(suite="hidden", code_seq=last.seq, passed=3, failed=1)
    recorded = rig.service.test_run(sid, run)
    assert isinstance(recorded.event, TestRun)
    with pytest.raises(ActionRefused):
        rig.service.test_run(sid, run)  # only once
    visible = BrowserTestRun(suite="visible", code_seq=last.seq, passed=1, failed=0)
    with pytest.raises(ActionRefused, match="this question"):
        rig.service.test_run(sid, visible)
    # The late run belongs to the coding question, whose code it ran on.
    questions = rig.service.questions(sid)
    assert recorded in questions[0].events
    assert recorded not in questions[1].events


def test_an_ended_session_still_takes_the_hidden_run_of_an_earlier_question(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    last = rig.service.code_snapshot(sid, "def fit_messages(): ...\n")
    rig.service.next_question(sid, 0)
    rig.service.end(sid)
    run = BrowserTestRun(suite="hidden", code_seq=last.seq, passed=4, failed=0)
    assert isinstance(rig.service.test_run(sid, run).event, TestRun)
    with pytest.raises(SessionClosedError):
        rig.service.candidate_turn(sid, "one more thing")


def test_try_again_asks_the_same_questions(rig: Rig) -> None:
    sid = rig.service.start(BOTH, job_level="mid")
    again = rig.service.retry(sid)
    meta = rig.service.meta(again)
    assert meta.question_ids == ("token-budget", "shared-case")
    assert (meta.retry_of, meta.job_level) == (sid, "mid")


@pytest.mark.parametrize(
    ("ids", "error"),
    [
        ([], ActionRefused),
        (["token-budget", "token-budget"], ActionRefused),
        (["token-budget", "shared-case"] * 3, ActionRefused),
        (["token-budget", "no-such-problem"], UnknownProblemError),
    ],
)
def test_a_session_refuses_no_question_a_repeat_too_many_or_an_unknown_one(
    rig: Rig, ids: list[str], error: type[Exception]
) -> None:
    with pytest.raises(error):
        rig.service.start(ids)
    assert rig.store.list_sessions(10) == []


def test_the_problem_and_question_of_a_session_follow_the_open_question(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    assert rig.service.problem_of(sid).id == "token-budget"
    rig.service.next_question(sid, 0)
    assert rig.service.problem_of(sid).id == "shared-case"
    assert rig.service.problem_of(sid, 0).id == "token-budget"
    assert rig.service.question(sid).index == 1
    with pytest.raises(ActionRefused):
        rig.service.problem_of(sid, 2)


def test_the_interviewer_is_given_only_the_open_question_and_its_problem(rig: Rig) -> None:
    sid = rig.service.start(BOTH)
    rig.service.candidate_turn(sid, "Can messages be empty?")
    rig.service.next_question(sid, 0)
    turn = rig.service.candidate_turn(sid, "How many agents share a case?")
    ctx = turn_context(rig.service, sid, mode="checked")
    assert ctx.problem.id == "shared-case"
    assert ctx.events[-1] == turn
    texts = [e.event.text for e in ctx.events if isinstance(e.event, Turn)]
    assert texts == ["How many agents share a case?"]
    assert not any(isinstance(e.event, QuestionStarted) for e in ctx.events)


def test_split_questions_puts_each_event_with_its_question() -> None:
    events = numbered(
        [
            PhaseEntered(at_ms=0, phase="clarify", reason="start"),
            CodeSnapshot(at_ms=10, language="python", code="x = 1\n"),
            QuestionStarted(at_ms=20, index=1, problem_id="shared-case", reason="candidate"),
            PhaseEntered(at_ms=20, phase="requirements", reason="start"),
            TestRun(
                at_ms=30,
                suite="hidden",
                code_seq=2,
                passed=1,
                failed=0,
                provenance="browser",
            ),
            Turn(at_ms=40, speaker="candidate", text="Peak load?"),
        ]
    )
    first, second = split_questions(events, BOTH)
    assert [e.seq for e in first.events] == [1, 2, 5]
    assert [e.seq for e in second.events] == [4, 6]
    assert (first.closed, second.closed) == (True, False)
    assert (second.index, second.problem_id, second.started_at_ms) == (1, "shared-case", 20)


def test_split_questions_of_an_old_log_is_one_question() -> None:
    events = numbered(
        [PhaseEntered(at_ms=0, phase="clarify"), SessionEnded(at_ms=5, reason="timer")]
    )
    (only,) = split_questions(events, ["token-budget"])
    assert only.events == events
    assert only.closed
