import pytest
from pydantic import TypeAdapter, ValidationError

from interviewloop.events import (
    CodeSnapshot,
    Diagram,
    Hint,
    IntegritySignal,
    NewEvent,
    PhaseEntered,
    Probe,
    SessionEnded,
    StatedNumber,
    TestRun,
    Turn,
)

SAMPLES: list[NewEvent] = [
    Turn(at_ms=10, speaker="candidate", text="I would cache the prefix."),
    CodeSnapshot(at_ms=20, language="python", code="def f():\n    return 1\n"),
    TestRun(
        at_ms=30,
        suite="hidden",
        code_seq=2,
        passed=2,
        failed=1,
        failures=["test_edge"],
        provenance="browser",
    ),
    Diagram(at_ms=40, scene={"elements": [{"id": "a", "type": "rectangle"}]}),
    Hint(at_ms=50, level=2, text="Think about the budget."),
    PhaseEntered(at_ms=60, phase="design", reason="timer"),
    SessionEnded(at_ms=65, reason="candidate"),
    Probe(at_ms=70, topic="failure modes", text="What if the queue backs up?"),
    StatedNumber(at_ms=80, label="requests per second", value=120.5, unit="1/s"),
    IntegritySignal(at_ms=90, signal="paste", chars=400, duration_ms=None),
]

ADAPTER: TypeAdapter[NewEvent] = TypeAdapter(NewEvent)


def test_samples_cover_every_event_kind() -> None:
    kinds = {event.kind for event in SAMPLES}
    assert len(kinds) == 10


@pytest.mark.parametrize("event", SAMPLES, ids=lambda e: e.kind)
def test_every_event_type_round_trips_through_json(event: NewEvent) -> None:
    assert ADAPTER.validate_json(ADAPTER.dump_json(event)) == event


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ADAPTER.validate_python({"kind": "secret_score", "at_ms": 1})


def test_missing_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ADAPTER.validate_python({"kind": "turn", "at_ms": 1, "speaker": "candidate"})


def test_extra_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ADAPTER.validate_python(
            {"kind": "turn", "at_ms": 1, "speaker": "candidate", "text": "hi", "score": 4}
        )


def test_negative_time_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Turn(at_ms=-1, speaker="candidate", text="hi")


def test_events_are_immutable() -> None:
    event = Turn(at_ms=1, speaker="candidate", text="hi")
    with pytest.raises(ValidationError):
        event.text = "changed"  # type: ignore[misc]


def test_a_test_run_must_say_which_suite_and_which_code() -> None:
    with pytest.raises(ValidationError):
        ADAPTER.validate_python(
            {"kind": "test_run", "at_ms": 1, "passed": 1, "failed": 0, "provenance": "browser"}
        )
    with pytest.raises(ValidationError):
        TestRun(at_ms=1, suite="secret", code_seq=1, passed=1, failed=0, provenance="browser")
    with pytest.raises(ValidationError):
        TestRun(at_ms=1, suite="visible", code_seq=0, passed=1, failed=0, provenance="browser")


def test_an_old_phase_event_without_a_reason_still_loads() -> None:
    event = ADAPTER.validate_python({"kind": "phase_entered", "at_ms": 5, "phase": "clarify"})
    assert isinstance(event, PhaseEntered) and event.reason is None


def test_an_unknown_phase_reason_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ADAPTER.validate_python(
            {"kind": "phase_entered", "at_ms": 5, "phase": "clarify", "reason": "whim"}
        )


def test_an_old_turn_without_a_source_is_typed_and_corrects_nothing() -> None:
    event = ADAPTER.validate_python(
        {"kind": "turn", "at_ms": 1, "speaker": "candidate", "text": "hello"}
    )
    assert isinstance(event, Turn) and event.source == "typed" and event.corrects is None


def test_a_spoken_turn_and_its_correction_round_trip() -> None:
    said = Turn(at_ms=1, speaker="candidate", text="BM 25", source="speech")
    fixed = Turn(at_ms=2, speaker="candidate", text="BM25", corrects=1)
    for event in (said, fixed):
        assert ADAPTER.validate_json(event.model_dump_json()) == event
    with pytest.raises(ValidationError):
        Turn(at_ms=1, speaker="candidate", text="x", source="telepathy")
    with pytest.raises(ValidationError):
        Turn(at_ms=1, speaker="candidate", text="x", corrects=0)


def test_an_old_session_without_a_mode_is_a_text_interview() -> None:
    from datetime import UTC, datetime

    from interviewloop.events import SessionMeta

    meta = SessionMeta.model_validate(
        {"problem_id": "p", "interview_type": "design", "started_at": datetime.now(UTC)}
    )
    assert meta.mode == "text"
    assert SessionMeta.model_validate({**meta.model_dump(), "mode": "voice"}).mode == "voice"


def test_an_old_test_run_without_an_outcome_still_loads_as_one_that_ran() -> None:
    saved = {
        "kind": "test_run",
        "at_ms": 30,
        "suite": "hidden",
        "code_seq": 2,
        "passed": 2,
        "failed": 1,
        "failures": ["test_edge"],
        "provenance": "browser",
    }
    event = ADAPTER.validate_python(saved)
    assert event.model_dump() == {**saved, "outcome": "ran"}


def test_a_test_run_may_say_it_did_not_load_or_timed_out_and_nothing_else() -> None:
    run = {
        "kind": "test_run",
        "at_ms": 1,
        "suite": "hidden",
        "code_seq": 1,
        "passed": 0,
        "failed": 0,
        "provenance": "browser",
    }
    for outcome in ("load_error", "timeout"):
        event = ADAPTER.validate_python({**run, "outcome": outcome})
        assert ADAPTER.validate_json(ADAPTER.dump_json(event)).model_dump()["outcome"] == outcome
    with pytest.raises(ValidationError, match="outcome"):
        ADAPTER.validate_python({**run, "outcome": "skipped"})
