import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from interviewloop.events import (
    CorruptEventError,
    EventStore,
    NewEvent,
    SessionId,
    SessionMeta,
    Turn,
    UnknownSessionError,
)
from interviewloop.events.types import CodeSnapshot, PhaseEntered


def meta(problem_id: str = "token-budget") -> SessionMeta:
    return SessionMeta(
        problem_id=problem_id,
        interview_type="coding",
        started_at=datetime(2026, 12, 18, 9, 0, tzinfo=UTC),
    )


@pytest.fixture
def store(tmp_path: Path) -> EventStore:
    return EventStore(tmp_path / "events.db")


def test_a_saved_session_loads_back_identically(store: EventStore) -> None:
    session_id = store.create_session(meta())
    sent: list[NewEvent] = [
        PhaseEntered(at_ms=0, phase="intro"),
        Turn(at_ms=5, speaker="interviewer", text="Hello."),
        CodeSnapshot(at_ms=9, language="python", code="x = 1\n"),
    ]
    stored = [store.append(session_id, event) for event in sent]
    assert [e.seq for e in stored] == [1, 2, 3]
    assert [e.event for e in store.read(session_id)] == sent
    assert store.read(session_id) == stored
    assert store.get_meta(session_id) == meta()


def test_two_sessions_number_independently(store: EventStore) -> None:
    first = store.create_session(meta("a"))
    second = store.create_session(meta("b"))
    store.append(first, Turn(at_ms=1, speaker="candidate", text="one"))
    store.append(first, Turn(at_ms=2, speaker="candidate", text="two"))
    only = store.append(second, Turn(at_ms=1, speaker="candidate", text="solo"))
    assert only.seq == 1
    assert [e.seq for e in store.read(first)] == [1, 2]


def test_reading_an_unknown_session_fails(store: EventStore) -> None:
    with pytest.raises(UnknownSessionError):
        store.read(SessionId("missing"))
    with pytest.raises(UnknownSessionError):
        store.append(SessionId("missing"), Turn(at_ms=1, speaker="candidate", text="hi"))


def test_update_and_delete_are_rejected_by_the_database(tmp_path: Path) -> None:
    path = tmp_path / "events.db"
    store = EventStore(path)
    session_id = store.create_session(meta())
    store.append(session_id, Turn(at_ms=1, speaker="candidate", text="hi"))
    with sqlite3.connect(path) as raw:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            raw.execute("UPDATE events SET payload = '{}'")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            raw.execute("DELETE FROM events")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            raw.execute("DELETE FROM sessions")
    assert len(store.read(session_id)) == 1


def test_a_malformed_stored_row_raises_corrupt_event(tmp_path: Path) -> None:
    path = tmp_path / "events.db"
    store = EventStore(path)
    session_id = store.create_session(meta())
    with sqlite3.connect(path) as raw:
        raw.execute(
            "INSERT INTO events (session_id, seq, kind, payload) VALUES (?, 1, 'turn', ?)",
            (session_id, '{"kind": "turn", "at_ms": 1}'),
        )
    with pytest.raises(CorruptEventError) as info:
        store.read(session_id)
    assert session_id in str(info.value)
    assert "seq 1" in str(info.value)


def test_a_second_store_reads_what_the_first_wrote(tmp_path: Path) -> None:
    path = tmp_path / "events.db"
    writer = EventStore(path)
    session_id = writer.create_session(meta())
    writer.append(session_id, Turn(at_ms=1, speaker="candidate", text="hi"))
    reader = EventStore(path)
    assert reader.read(session_id) == writer.read(session_id)


def test_appending_1000_events_and_reading_them_back_is_fast(store: EventStore) -> None:
    import time

    session_id = store.create_session(meta())
    started = time.perf_counter()
    for i in range(1000):
        store.append(session_id, Turn(at_ms=i, speaker="candidate", text=f"line {i}"))
    events = store.read(session_id)
    elapsed = time.perf_counter() - started
    assert [e.seq for e in events] == list(range(1, 1001))
    assert elapsed < 2.0


def test_a_session_saved_before_job_levels_reads_as_senior() -> None:
    old = (
        '{"problem_id": "token-budget", "interview_type": "coding", '
        '"started_at": "2026-12-18T09:00:00Z"}'
    )
    assert SessionMeta.model_validate_json(old).job_level == "senior"
