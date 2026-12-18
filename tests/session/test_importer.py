import json
import sqlite3
from pathlib import Path

import pytest

from interviewloop.evaluator.session_file import SessionFileError
from interviewloop.events import EventStore
from interviewloop.session import import_session

SESSION = Path(__file__).parents[1] / "evaluator" / "fixtures" / "session.json"


def count_sessions(db: Path) -> int:
    with sqlite3.connect(db) as conn:
        return int(conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])


def test_an_imported_session_reads_back_in_order(tmp_path: Path) -> None:
    store = EventStore(tmp_path / "db")
    session_id = import_session(store, SESSION)
    events = store.read(session_id)
    assert [e.seq for e in events] == list(range(1, 8))
    assert events[1].event.kind == "turn"
    assert store.get_meta(session_id).problem_id == "mini-coding"


def test_a_bad_file_creates_nothing_and_names_the_field(tmp_path: Path) -> None:
    broken = json.loads(SESSION.read_text())
    del broken["events"][1]["speaker"]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(broken))
    store = EventStore(tmp_path / "db")
    with pytest.raises(SessionFileError, match=r"events\.1\.turn\.speaker"):
        import_session(store, bad)
    assert count_sessions(tmp_path / "db") == 0
