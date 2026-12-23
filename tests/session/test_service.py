import ast
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import START_MS, problem

from interviewloop.events import (
    CodeSnapshot,
    EventStore,
    Hint,
    PhaseEntered,
    Probe,
    SessionEnded,
    SessionId,
    TestRun,
    Turn,
)
from interviewloop.session import (
    HINT_OFFER_TEXT,
    REDIRECT_TOPIC,
    ActionRefused,
    BrowserTestRun,
    FakeClock,
    HiddenTestsLockedError,
    NoMoreHints,
    SessionClosedError,
    SessionService,
    UnknownProblemError,
)

CODING = problem("token-budget").model_copy(update={"hidden_tests_stage": "test"})
DESIGN = problem("shared-case")
PROBLEMS = {CODING.id: CODING, DESIGN.id: DESIGN}
MIN = 60_000


class Rig:
    def __init__(self, tmp_path: Path) -> None:
        self.store = EventStore(tmp_path / "events.db")
        self.clock = FakeClock(START_MS)
        self.service = SessionService(self.store, self.clock, PROBLEMS)

    def start(self, problem_id: str = "token-budget") -> SessionId:
        return self.service.start(problem_id)

    def kinds(self, sid: SessionId) -> list[str]:
        return [e.event.kind for e in self.store.read(sid)]


@pytest.fixture
def rig(tmp_path: Path) -> Rig:
    return Rig(tmp_path)


def test_a_session_records_its_job_level_and_a_retry_keeps_it(rig: Rig) -> None:
    sid = rig.service.start("token-budget", job_level="mid")
    assert rig.service.meta(sid).job_level == "mid"
    again = rig.service.retry(sid)
    assert rig.service.meta(again).job_level == "mid"
    assert rig.service.meta(rig.start()).job_level == "senior"


def test_starting_writes_the_first_stage_at_time_zero(rig: Rig) -> None:
    sid = rig.start()
    (first,) = rig.store.read(sid)
    assert first.event == PhaseEntered(at_ms=0, phase="clarify", reason="start")
    meta = rig.store.get_meta(sid)
    assert meta.problem_id == "token-budget" and meta.deadline_mode == "auto"


def test_an_unknown_problem_creates_nothing(rig: Rig) -> None:
    with pytest.raises(UnknownProblemError):
        rig.service.start("nope")


def test_each_candidate_action_becomes_the_right_event_at_the_right_time(rig: Rig) -> None:
    sid = rig.start()
    rig.clock.advance(10_000)
    turn = rig.service.candidate_turn(sid, "  Can a pinned message be a tool call?  ")
    assert turn.event == Turn(
        at_ms=10_000, speaker="candidate", text="Can a pinned message be a tool call?"
    )
    rig.clock.advance(5_000)
    code = rig.service.code_snapshot(sid, "def fit_messages(): ...")
    assert isinstance(code.event, CodeSnapshot) and code.event.at_ms == 15_000
    rig.service.integrity(sid, "paste", chars=300)
    rig.service.diagram(sid, {"elements": []})
    run = rig.service.test_run(
        sid, BrowserTestRun(suite="visible", code_seq=code.seq, passed=3, failed=1, failures=["t"])
    )
    assert isinstance(run.event, TestRun) and run.event.provenance == "browser"
    assert rig.kinds(sid) == [
        "phase_entered",
        "turn",
        "code_snapshot",
        "integrity_signal",
        "diagram",
        "test_run",
    ]
    assert [e.seq for e in rig.store.read(sid)] == [1, 2, 3, 4, 5, 6]


def test_a_refused_action_writes_nothing(rig: Rig) -> None:
    sid = rig.start()
    calls: list[Callable[[], object]] = [
        lambda: rig.service.candidate_turn(sid, "   "),
        lambda: rig.service.candidate_turn(sid, "x" * 20_001),
        lambda: rig.service.code_snapshot(sid, "x" * 100_001),
        lambda: rig.service.test_run(
            sid, BrowserTestRun(suite="visible", code_seq=7, passed=1, failed=0)
        ),
    ]
    for call in calls:
        with pytest.raises(ActionRefused):
            call()
    assert rig.kinds(sid) == ["phase_entered"]


def test_a_test_run_must_point_at_a_code_snapshot(rig: Rig) -> None:
    sid = rig.start()
    turn = rig.service.candidate_turn(sid, "hello there")
    with pytest.raises(ActionRefused, match="code_seq"):
        rig.service.test_run(
            sid, BrowserTestRun(suite="visible", code_seq=turn.seq, passed=1, failed=0)
        )


def test_events_never_go_back_in_time_even_if_the_clock_does(rig: Rig) -> None:
    sid = rig.start()
    rig.clock.advance(30_000)
    rig.service.candidate_turn(sid, "first words here")
    rig.clock._now = START_MS + 1_000  # a clock that jumped back
    second = rig.service.candidate_turn(sid, "second words here")
    assert second.event.at_ms == 30_000


def test_advance_moves_one_stage_and_a_repeat_changes_nothing(rig: Rig) -> None:
    sid = rig.start()
    rig.clock.advance(MIN)
    assert rig.service.advance(sid, "clarify").stage == "approach"
    assert rig.service.advance(sid, "clarify").stage == "approach"
    assert rig.kinds(sid).count("phase_entered") == 2
    reason = rig.store.read(sid)[1].event
    assert isinstance(reason, PhaseEntered) and reason.reason == "candidate"


def test_advance_from_the_last_stage_is_refused(rig: Rig) -> None:
    sid = rig.start()
    for stage in ("clarify", "approach", "code", "test"):
        rig.service.advance(sid, stage)
    with pytest.raises(ActionRefused, match="last stage"):
        rig.service.advance(sid, "wrap_up")


def test_two_threads_advancing_the_same_stage_write_one_event(rig: Rig) -> None:
    sid = rig.start()
    threads = [
        threading.Thread(target=rig.service.advance, args=(sid, "clarify")) for _ in range(8)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert rig.kinds(sid).count("phase_entered") == 2


def test_a_stage_that_runs_past_its_minutes_does_not_move(rig: Rig) -> None:
    sid = rig.start()
    rig.clock.advance(20 * MIN)
    state = rig.service.tick(sid)
    assert state.stage == "clarify" and state.session_ends_ms == 45 * MIN
    rig.service.candidate_turn(sid, "still on the first question")
    assert rig.kinds(sid) == ["phase_entered", "turn"]


def test_the_session_ends_at_the_planned_time_and_then_refuses_actions(rig: Rig) -> None:
    sid = rig.start()
    rig.clock.advance(45 * MIN - 1)
    assert not rig.service.tick(sid).ended
    rig.clock.advance(1)
    assert rig.service.tick(sid).ended
    last = rig.store.read(sid)[-1].event
    assert last == SessionEnded(at_ms=45 * MIN, reason="timer")
    count = len(rig.store.read(sid))
    with pytest.raises(SessionClosedError):
        rig.service.candidate_turn(sid, "one more thing please")
    with pytest.raises(SessionClosedError):
        rig.service.give_hint(sid)
    assert len(rig.store.read(sid)) == count


def test_an_end_noticed_late_is_recorded_at_the_planned_time(rig: Rig) -> None:
    sid = rig.start()
    rig.clock.advance(300 * MIN)
    assert rig.service.tick(sid).ended
    assert rig.store.read(sid)[-1].event == SessionEnded(at_ms=45 * MIN, reason="timer")
    assert rig.kinds(sid) == ["phase_entered", "session_ended"]


def test_ending_twice_writes_one_event(rig: Rig) -> None:
    sid = rig.start()
    assert rig.service.end(sid).ended
    assert rig.service.end(sid).ended
    assert rig.kinds(sid).count("session_ended") == 1
    assert rig.store.read(sid)[-1].event == SessionEnded(at_ms=0, reason="candidate")


def test_a_restarted_service_agrees_with_the_running_one(rig: Rig) -> None:
    sid = rig.start()
    rig.clock.advance(8 * MIN)
    live = rig.service.state(sid)
    fresh = SessionService(rig.store, rig.clock, PROBLEMS)
    assert fresh.state(sid) == live


def test_the_hint_ladder_comes_in_order_word_for_word_and_then_runs_out(rig: Rig) -> None:
    sid = rig.start()
    for step in CODING.hints:
        event = rig.service.give_hint(sid)
        assert not isinstance(event, NoMoreHints)
        assert event.event == Hint(at_ms=0, level=step.level, text=step.text)
    assert isinstance(rig.service.give_hint(sid), NoMoreHints)
    assert rig.kinds(sid).count("hint") == 3


def test_an_offer_writes_no_hint_and_cannot_be_repeated_while_open(rig: Rig) -> None:
    sid = rig.start()
    offer = rig.service.offer_hint(sid)
    assert not isinstance(offer, NoMoreHints)
    assert offer.event == Probe(at_ms=0, topic="hint_offer", text=HINT_OFFER_TEXT)
    assert rig.service.state(sid).hint_offer_open and "hint" not in rig.kinds(sid)
    with pytest.raises(ActionRefused, match="already"):
        rig.service.offer_hint(sid)
    rig.service.give_hint(sid)
    assert not rig.service.state(sid).hint_offer_open
    rig.service.offer_hint(sid)


def test_no_offer_is_made_when_the_ladder_is_used_up(rig: Rig) -> None:
    sid = rig.start()
    for _ in CODING.hints:
        rig.service.give_hint(sid)
    assert isinstance(rig.service.offer_hint(sid), NoMoreHints)
    assert "probe" not in rig.kinds(sid)


def test_hidden_tests_are_refused_until_their_stage_has_ended(rig: Rig) -> None:
    sid = rig.start()
    code = rig.service.code_snapshot(sid, "def fit_messages(): ...")
    hidden = BrowserTestRun(suite="hidden", code_seq=code.seq, passed=10, failed=6)
    for stage in ("clarify", "approach", "code"):
        rig.service.advance(sid, stage)
    with pytest.raises(HiddenTestsLockedError):
        rig.service.test_run(sid, hidden)
    rig.service.advance(sid, "test")
    saved = rig.service.test_run(sid, hidden)
    assert isinstance(saved.event, TestRun) and saved.event.suite == "hidden"


def test_a_problem_without_a_hidden_stage_refuses_hidden_tests(rig: Rig) -> None:
    sid = rig.start("shared-case")
    snapshot = rig.service.code_snapshot(sid, "x = 1")
    with pytest.raises(HiddenTestsLockedError):
        rig.service.test_run(
            sid, BrowserTestRun(suite="hidden", code_seq=snapshot.seq, passed=1, failed=0)
        )


def _hidden(seq: int) -> BrowserTestRun:
    return BrowserTestRun(suite="hidden", code_seq=seq, passed=10, failed=6)


@pytest.mark.parametrize("how", ["button", "clock"])
def test_after_the_end_one_hidden_run_on_the_last_code_is_recorded(rig: Rig, how: str) -> None:
    sid = rig.start()  # the test stage is never reached
    older = rig.service.code_snapshot(sid, "x = 1")
    last = rig.service.code_snapshot(sid, "x = 2")
    if how == "button":
        rig.service.end(sid)
    else:
        rig.clock.advance(45 * MIN)
    assert rig.service.state(sid).hidden_tests_released
    with pytest.raises(SessionClosedError):
        rig.service.test_run(sid, _hidden(older.seq))
    with pytest.raises(SessionClosedError):
        rig.service.test_run(
            sid, BrowserTestRun(suite="visible", code_seq=last.seq, passed=1, failed=0)
        )
    saved = rig.service.test_run(sid, _hidden(last.seq))
    assert isinstance(saved.event, TestRun) and saved.event.provenance == "browser"
    with pytest.raises(SessionClosedError):
        rig.service.test_run(sid, _hidden(last.seq))
    assert rig.kinds(sid)[-2:] == ["session_ended", "test_run"]


def test_a_hidden_run_on_older_code_does_not_stop_the_one_on_the_last(rig: Rig) -> None:
    sid = rig.start()
    for stage in ("clarify", "approach", "code", "test"):
        rig.service.advance(sid, stage)
    older = rig.service.code_snapshot(sid, "x = 1")
    rig.service.test_run(sid, _hidden(older.seq))
    last = rig.service.code_snapshot(sid, "x = 2")
    rig.service.end(sid)
    rig.service.test_run(sid, _hidden(last.seq))


def test_no_second_hidden_run_after_the_end_if_the_last_code_already_has_one(rig: Rig) -> None:
    sid = rig.start()
    for stage in ("clarify", "approach", "code", "test"):
        rig.service.advance(sid, stage)
    last = rig.service.code_snapshot(sid, "x = 1")
    rig.service.test_run(sid, _hidden(last.seq))
    rig.service.end(sid)
    with pytest.raises(SessionClosedError):
        rig.service.test_run(sid, _hidden(last.seq))


def test_a_design_problem_records_no_hidden_run_after_the_end(rig: Rig) -> None:
    sid = rig.start("shared-case")
    snapshot = rig.service.code_snapshot(sid, "x = 1")
    rig.service.end(sid)
    with pytest.raises(SessionClosedError):
        rig.service.test_run(sid, _hidden(snapshot.seq))


def test_the_service_imports_no_provider_and_no_model_layer() -> None:
    package = Path(__file__).parents[2] / "src" / "interviewloop" / "session"
    banned = ("interviewloop.models", "anthropic", "google", "openai", "httpx")
    for path in package.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            assert not [n for n in names if n.startswith(banned)], (path.name, names)


def test_only_the_session_package_writes_to_the_event_store() -> None:
    src = Path(__file__).parents[2] / "src" / "interviewloop"
    writers = {
        path.relative_to(src).parts[0]
        for path in src.rglob("*.py")
        if "EventStore" in path.read_text() and ".append(" in path.read_text()
    }
    assert writers <= {"session", "events"}


def test_200_actions_with_sqlite_writes_take_under_two_seconds(rig: Rig) -> None:
    sid = rig.start()
    begin = time.perf_counter()
    for i in range(200):
        rig.clock.advance(100)
        rig.service.candidate_turn(sid, f"a thought number {i}")
    assert time.perf_counter() - begin < 2.0


def test_entering_a_later_stage_records_every_stage_passed(rig: Rig) -> None:
    sid = rig.start()
    ids = [s.id for s in CODING.stages]
    written = rig.service.enter_stage(sid, ids[2])
    assert [(e.event.phase, e.event.reason) for e in written] == [  # type: ignore[union-attr]
        (ids[1], "interviewer"),
        (ids[2], "interviewer"),
    ]
    assert rig.service.state(sid).stage == ids[2]


@pytest.mark.parametrize("target", ["clarify", "no-such-stage"])
def test_entering_the_same_or_an_unknown_stage_writes_nothing(rig: Rig, target: str) -> None:
    sid = rig.start()
    assert rig.service.enter_stage(sid, target) == []
    assert rig.kinds(sid) == ["phase_entered"]


def test_a_stage_cannot_be_entered_after_the_end(rig: Rig) -> None:
    sid = rig.start()
    rig.service.end(sid)
    with pytest.raises(SessionClosedError):
        rig.service.enter_stage(sid, CODING.stages[1].id)


def test_a_session_records_whether_it_is_spoken(rig: Rig) -> None:
    assert rig.service.meta(rig.start()).mode == "text"
    assert rig.service.meta(rig.service.start("shared-case", mode="voice")).mode == "voice"


def test_a_candidate_turn_can_be_corrected_while_the_interview_is_open(rig: Rig) -> None:
    sid = rig.service.start("shared-case", mode="voice")
    said = rig.service.candidate_turn(sid, "I would use a BM 25 index", source="speech")
    fixed = rig.service.correct(sid, said.seq, "  I would use a BM25 index ")
    assert fixed.event == Turn(
        at_ms=0, speaker="candidate", text="I would use a BM25 index", corrects=said.seq
    )
    assert [e.event.kind for e in rig.store.read(sid)] == ["phase_entered", "turn", "turn"]


def test_a_correction_of_anything_but_a_candidate_turn_is_refused(rig: Rig) -> None:
    sid = rig.start("shared-case")
    said = rig.service.candidate_turn(sid, "hello")
    asked = rig.service.interviewer_turn(sid, "What is the peak load?")
    fixed = rig.service.correct(sid, said.seq, "hello there")
    before = len(rig.store.read(sid))
    for seq in (1, asked.seq, fixed.seq, 999):
        with pytest.raises(ActionRefused):
            rig.service.correct(sid, seq, "new words")
    with pytest.raises(ActionRefused):
        rig.service.correct(sid, said.seq, "   ")
    assert len(rig.store.read(sid)) == before


def test_a_correction_after_the_end_is_refused(rig: Rig) -> None:
    sid = rig.start("shared-case")
    said = rig.service.candidate_turn(sid, "hello")
    rig.service.end(sid)
    with pytest.raises(SessionClosedError):
        rig.service.correct(sid, said.seq, "hello there")


def test_a_spoken_redirect_is_written_as_a_redirect_probe(rig: Rig) -> None:
    sid = rig.service.start("shared-case", mode="voice")
    asked = rig.service.redirect(sid, "The statement says refunds move real money. How?")
    assert asked.event == Probe(
        at_ms=0, topic=REDIRECT_TOPIC, text="The statement says refunds move real money. How?"
    )
    assert REDIRECT_TOPIC == "redirect"
    rig.service.end(sid)
    with pytest.raises(SessionClosedError):
        rig.service.redirect(sid, "Too late.")
