import time
from pathlib import Path

import pytest
from helpers import numbered, problem

from interviewloop.evaluator.session_file import load_session_file
from interviewloop.events import (
    CodeSnapshot,
    Diagram,
    Hint,
    NewEvent,
    PhaseEntered,
    Probe,
    SessionEnded,
    Turn,
)
from interviewloop.session import (
    HINT_OFFER_TEXT,
    HINT_OFFER_TOPIC,
    DeadlinePolicy,
    state_from_events,
)

MIN = 60_000
CODING = problem("token-budget")
DESIGN = problem("shared-case")
AUTO = DeadlinePolicy("auto")


def started(*more: NewEvent) -> list[NewEvent]:
    return [PhaseEntered(at_ms=0, phase="clarify", reason="start"), *more]


def state(events: list[NewEvent], now: int, policy: DeadlinePolicy = AUTO, p=CODING):  # type: ignore[no-untyped-def]
    return state_from_events(numbered(events), p, policy, now)


def test_the_first_stage_has_a_deadline_and_the_session_has_an_end() -> None:
    s = state(started(), 0)
    assert s.stage == "clarify"
    assert s.stage_ends_ms == 5 * MIN
    assert s.session_ends_ms == 45 * MIN
    assert s.due is None and not s.ended


def test_design_session_length_is_the_sum_of_its_stages() -> None:
    s = state_from_events(
        numbered([PhaseEntered(at_ms=0, phase="requirements", reason="start")]),
        DESIGN,
        AUTO,
        0,
    )
    assert s.session_ends_ms == 55 * MIN


def test_a_session_never_runs_past_the_sum_of_its_stage_minutes() -> None:
    events = started(PhaseEntered(at_ms=2 * MIN, phase="approach", reason="candidate"))
    s = state(events, 2 * MIN)
    assert s.session_ends_ms is not None and s.session_ends_ms <= 45 * MIN


def test_auto_mode_is_due_at_the_deadline_and_not_before() -> None:
    assert state(started(), 5 * MIN - 1).due is None
    due = state(started(), 5 * MIN + 30_000).due
    assert due is not None and due.kind == "next_stage" and due.at_ms == 5 * MIN


def test_the_last_stage_is_followed_by_the_end() -> None:
    events = started(PhaseEntered(at_ms=40 * MIN, phase="wrap_up", reason="timer"))
    due = state(events, 45 * MIN).due
    assert due is not None and due.kind == "end" and due.at_ms == 45 * MIN


def test_grace_mode_warns_first_and_moves_on_after_the_grace_period() -> None:
    policy = DeadlinePolicy("grace", grace_ms=60_000)
    during = state(started(), 5 * MIN + 10_000, policy)
    assert during.overrun_warning and during.due is None
    after = state(started(), 6 * MIN, policy)
    assert after.due is not None and after.due.at_ms == 6 * MIN and not after.overrun_warning


def test_warn_mode_never_moves_the_stage() -> None:
    policy = DeadlinePolicy("warn")
    s = state(started(), 90 * MIN, policy)
    assert s.due is None and s.overrun_warning and s.stage == "clarify"


def test_auto_mode_shows_no_warning() -> None:
    assert not state(started(), 5 * MIN + 1).overrun_warning


def test_stuck_time_resets_on_code_and_candidate_turns_only() -> None:
    events = started(
        Turn(at_ms=1 * MIN, speaker="candidate", text="a question"),
        Turn(at_ms=2 * MIN, speaker="interviewer", text="an answer"),
    )
    assert state(events, 4 * MIN).stuck_for_ms == 3 * MIN
    events.append(CodeSnapshot(at_ms=3 * MIN, language="python", code="x = 1"))
    assert state(events, 4 * MIN).stuck_for_ms == MIN


def test_drawing_counts_as_activity() -> None:
    events = started(Turn(at_ms=1 * MIN, speaker="candidate", text="a question"))
    events.append(Diagram(at_ms=7 * MIN, scene={"elements": []}))
    assert state(events, 7 * MIN + 1000, p=CODING).stuck_for_ms == 1000


def test_a_hint_offer_is_open_until_a_hint_an_answer_or_a_new_offer() -> None:
    offer = Probe(at_ms=6 * MIN, topic=HINT_OFFER_TOPIC, text=HINT_OFFER_TEXT)
    assert not state(started(), 7 * MIN).hint_offer_open
    open_state = state(started(offer), 7 * MIN)
    assert open_state.hint_offer_open and open_state.last_offer_at_ms == 6 * MIN
    hinted = started(offer, Hint(at_ms=7 * MIN, level=1, text="Think."))
    assert not state(hinted, 8 * MIN).hint_offer_open
    answered = started(offer, Turn(at_ms=7 * MIN, speaker="candidate", text="no thanks"))
    assert not state(answered, 8 * MIN).hint_offer_open
    again = started(offer, Turn(at_ms=7 * MIN, speaker="candidate", text="no"), offer)
    assert state(again, 8 * MIN).hint_offer_open


def test_other_probes_are_not_hint_offers() -> None:
    other = Probe(at_ms=MIN, topic="failure modes", text="What if it fails?")
    assert not state(started(other), 2 * MIN).hint_offer_open


def test_hints_are_counted() -> None:
    events = started(Hint(at_ms=MIN, level=1, text="a"), Hint(at_ms=2 * MIN, level=2, text="b"))
    assert state(events, 3 * MIN).hints_given == 2


def test_hidden_tests_are_released_when_their_stage_has_ended() -> None:
    gated = CODING.model_copy(update={"hidden_tests_stage": "test"})
    base: list[NewEvent] = started(PhaseEntered(at_ms=MIN, phase="test", reason="candidate"))
    assert not state_from_events(numbered(base), gated, AUTO, 2 * MIN).hidden_tests_released
    moved = [*base, PhaseEntered(at_ms=3 * MIN, phase="wrap_up", reason="candidate")]
    assert state_from_events(numbered(moved), gated, AUTO, 4 * MIN).hidden_tests_released
    ended = [*base, SessionEnded(at_ms=3 * MIN, reason="candidate")]
    assert state_from_events(numbered(ended), gated, AUTO, 4 * MIN).hidden_tests_released


def test_a_problem_with_no_hidden_stage_never_releases_hidden_tests() -> None:
    events = started(SessionEnded(at_ms=MIN, reason="candidate"))
    assert not state(events, 2 * MIN).hidden_tests_released


def test_an_ended_session_has_no_stage_and_nothing_due() -> None:
    s = state(started(SessionEnded(at_ms=MIN, reason="candidate")), 90 * MIN)
    assert s.ended and s.stage is None and s.due is None and s.stage_ends_ms is None


@pytest.mark.parametrize("name", ["coding-mid", "design-mid"])
def test_a_phase_1_session_file_still_gives_a_sensible_state(name: str) -> None:
    root = Path(__file__).parents[2]
    meta, events = load_session_file(root / "fixtures" / "sessions" / f"{name}.json")
    p = CODING if meta.interview_type == "coding" else DESIGN
    s = state_from_events(events, p, AUTO, events[-1].event.at_ms)
    assert s.stage == p.stages[-1].id
    assert s.hints_given >= 1 and not s.ended


def test_rebuilding_state_from_1000_events_is_fast() -> None:
    events: list[NewEvent] = started()
    for i in range(999):
        events.append(Turn(at_ms=i, speaker="candidate", text="word " * 10))
    numbered_events = numbered(events)
    begin = time.perf_counter()
    state_from_events(numbered_events, CODING, AUTO, 999)
    assert time.perf_counter() - begin < 0.05
