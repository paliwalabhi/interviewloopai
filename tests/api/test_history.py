"""`GET /api/sessions`: every past interview, newest first, a page at a time."""

import time
from pathlib import Path
from typing import Any

from api_helpers import Rig

from interviewloop.events import EventStore, PhaseEntered, SessionId, SessionMeta, Turn


def listed(rig: Rig, query: str = "") -> dict[str, Any]:
    response = rig.client.get(f"/api/sessions{query}")
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_an_empty_history_is_an_empty_list(tmp_path: Path) -> None:
    assert listed(Rig(tmp_path)) == {"sessions": [], "next_offset": None}


def test_sessions_come_newest_first_with_what_the_page_shows(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    first = rig.start("token-budget")
    rig.clock.advance(60_000)
    second = rig.client.post("/api/sessions", json={"problem_id": "shared-case", "mode": "voice"})
    later = str(second.json()["session_id"])
    assert rig.client.post(f"/api/sessions/{first}/end").status_code == 200
    page = listed(rig)
    assert [s["session_id"] for s in page["sessions"]] == [later, first]
    newest, oldest = page["sessions"]
    assert newest["problem_id"] == "shared-case" and newest["mode"] == "voice"
    assert newest["problem_title"] and newest["ended"] is False
    assert oldest["ended"] is True and oldest["mode"] == "text"
    assert newest["started_at"] > oldest["started_at"]
    # This server has no scoring, so no session has an evaluation status.
    assert newest["evaluation"] is None
    assert page["next_offset"] is None


def test_the_replay_opens_at_the_first_event_it_lists(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    sid = rig.start()
    assert listed(rig)["sessions"][0]["replay_seq"] is None  # only the first stage so far
    turn = rig.service.candidate_turn(SessionId(sid), "How many cases a day?")
    assert listed(rig)["sessions"][0]["replay_seq"] == turn.seq


def test_a_long_history_comes_in_pages_of_50(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    made = []
    for _ in range(55):
        made.append(rig.start())
        rig.clock.advance(1_000)
    page = listed(rig)
    assert len(page["sessions"]) == 50 and page["next_offset"] == 50
    rest = listed(rig, "?offset=50")
    assert len(rest["sessions"]) == 5 and rest["next_offset"] is None
    seen = [s["session_id"] for s in page["sessions"] + rest["sessions"]]
    assert seen == list(reversed(made))
    assert len(listed(rig, "?limit=10")["sessions"]) == 10
    for bad in ("?limit=0", "?limit=201", "?offset=-1"):
        assert rig.client.get(f"/api/sessions{bad}").status_code == 422


def test_an_imported_session_sorts_by_when_it_started(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    live = rig.start()
    store = EventStore(tmp_path / "events.db")
    older = store.create_session(
        SessionMeta.model_validate(
            {
                "problem_id": "shared-case",
                "interview_type": "design",
                "started_at": "2026-01-01T09:00:00Z",
            }
        )
    )
    store.append(older, PhaseEntered(at_ms=0, phase="requirements", reason="start"))
    store.append(older, Turn(at_ms=1, speaker="candidate", text="Hello"))
    assert [s["session_id"] for s in listed(rig)["sessions"]] == [live, older]


def test_200_sessions_list_in_under_200_ms(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    for i in range(200):
        sid = rig.start("token-budget" if i % 2 else "shared-case")
        rig.service.candidate_turn(SessionId(sid), "A question about the problem.")
        rig.service.interviewer_turn(SessionId(sid), "An answer.")
        rig.clock.advance(1_000)
    timings = []
    for _ in range(3):
        started = time.perf_counter()
        page = listed(rig, "?limit=200")
        timings.append(time.perf_counter() - started)
    assert len(page["sessions"]) == 200
    assert min(timings) < 0.2, timings
