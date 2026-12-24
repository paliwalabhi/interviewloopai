"""The HTTP API of a session that asks several questions."""

from pathlib import Path

from api_helpers import PROBLEMS, Rig

BOTH = ["token-budget", "shared-case"]
MIN = 60_000


def start_both(rig: Rig) -> dict[str, object]:
    response = rig.client.post("/api/sessions", json={"problem_ids": BOTH})
    assert response.status_code == 201, response.text
    return dict(response.json())


def test_a_session_of_two_questions_lists_them_and_opens_on_the_first(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    body = start_both(rig)
    assert body["problem"]["id"] == "token-budget"  # type: ignore[index]
    assert body["questions"] == [
        {
            "index": 0,
            "problem_id": "token-budget",
            "title": PROBLEMS["token-budget"].title,
            "interview_type": "coding",
        },
        {
            "index": 1,
            "problem_id": "shared-case",
            "title": PROBLEMS["shared-case"].title,
            "interview_type": "design",
        },
    ]
    state = body["state"]
    assert state["question_index"] == 0 and state["question_count"] == 2  # type: ignore[index]


def test_next_question_moves_on_and_the_session_shows_the_new_problem(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    sid = start_both(rig)["session_id"]
    response = rig.client.post(f"/api/sessions/{sid}/next-question", json={"from_question": 0})
    assert response.status_code == 200, response.text
    assert response.json()["question_index"] == 1
    assert response.json()["stage"] == PROBLEMS["shared-case"].stages[0].id
    again = rig.client.post(f"/api/sessions/{sid}/next-question", json={"from_question": 0})
    assert again.status_code == 200 and again.json()["question_index"] == 1
    session = rig.client.get(f"/api/sessions/{sid}").json()
    assert session["problem"]["id"] == "shared-case"
    events = rig.client.get(f"/api/sessions/{sid}/events").json()["events"]
    assert [e["event"]["kind"] for e in events][-2:] == ["question_started", "phase_entered"]
    last = rig.client.post(f"/api/sessions/{sid}/next-question", json={"from_question": 1})
    assert last.status_code == 422 and last.json()["error"]["code"] == "refused"


def test_a_session_of_one_question_lists_one(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    sid = rig.start("token-budget")
    session = rig.client.get(f"/api/sessions/{sid}").json()
    assert [q["problem_id"] for q in session["questions"]] == ["token-budget"]
    assert session["state"]["question_count"] == 1


def test_a_session_is_started_by_problem_id_or_problem_ids_not_both(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    both = rig.client.post(
        "/api/sessions", json={"problem_id": "token-budget", "problem_ids": BOTH}
    )
    neither = rig.client.post("/api/sessions", json={})
    empty = rig.client.post("/api/sessions", json={"problem_ids": []})
    twice = rig.client.post("/api/sessions", json={"problem_ids": ["token-budget"] * 2})
    unknown = rig.client.post("/api/sessions", json={"problem_ids": ["token-budget", "nope"]})
    assert [r.status_code for r in (both, neither, empty, twice, unknown)] == [
        422,
        422,
        422,
        422,
        404,
    ]
    assert twice.json()["error"]["code"] == "refused"
    assert rig.client.get("/api/sessions").json()["sessions"] == []


def test_the_tests_of_a_question_are_read_by_its_index(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    sid = start_both(rig)["session_id"]
    assert rig.client.get(f"/api/sessions/{sid}/visible-tests").status_code == 200
    locked = rig.client.get(f"/api/sessions/{sid}/hidden-tests?question=0")
    assert locked.status_code == 403
    rig.client.post(f"/api/sessions/{sid}/next-question", json={"from_question": 0})
    # The open question is the design one, which has no tests.
    assert rig.client.get(f"/api/sessions/{sid}/visible-tests").status_code == 404
    assert rig.client.get(f"/api/sessions/{sid}/visible-tests?question=0").status_code == 200
    # The finished coding question's hidden tests are open now.
    hidden = rig.client.get(f"/api/sessions/{sid}/hidden-tests?question=0")
    assert hidden.status_code == 200 and hidden.json()["suite"] == "hidden"
    assert rig.client.get(f"/api/sessions/{sid}/hidden-tests?question=5").status_code == 422


def test_the_history_counts_the_questions_and_try_again_keeps_them(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    sid = start_both(rig)["session_id"]
    listed = rig.client.get("/api/sessions").json()["sessions"]
    assert listed[0]["question_count"] == 2
    assert listed[0]["problem_id"] == "token-budget"
    again = rig.client.post(f"/api/sessions/{sid}/retry")
    assert again.status_code == 201
    assert [q["problem_id"] for q in again.json()["questions"]] == BOTH


def test_the_state_moves_to_the_next_question_when_the_time_is_over(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    sid = start_both(rig)["session_id"]
    minutes = sum(s.minutes for s in PROBLEMS["token-budget"].stages)
    rig.clock.advance(minutes * MIN + 1)
    state = rig.client.get(f"/api/sessions/{sid}/state").json()
    assert state["question_index"] == 1 and not state["ended"]
    assert (
        state["question_ends_ms"]
        == minutes * MIN + sum(s.minutes for s in PROBLEMS["shared-case"].stages) * MIN
    )
