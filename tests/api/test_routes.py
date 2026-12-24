import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from api_helpers import PROBLEMS, ROOT, Rig, frames

from interviewloop.events import SessionId, Turn
from interviewloop.interviewer.types import (
    Delta,
    GiveHint,
    OfferHint,
    ReplyPart,
    Said,
    TurnContext,
    Withheld,
)
from interviewloop.session import state_from_events

MIN = 60_000


@pytest.fixture
def rig(tmp_path: Path) -> Rig:
    return Rig(tmp_path)


def test_health(rig: Rig) -> None:
    assert rig.client.get("/api/health").json() == {"status": "ok"}


def test_problems_show_what_a_candidate_may_see_and_nothing_else(rig: Rig) -> None:
    response = rig.client.get("/api/problems")
    body = response.text
    ids = [p["id"] for p in response.json()["problems"]]
    assert sorted(ids) == ["shared-case", "token-budget"]
    for problem in PROBLEMS.values():
        assert all(h.text not in body for h in problem.hints)
        assert all(s.goal not in body for s in problem.stages)
    shared = next(p for p in response.json()["problems"] if p["id"] == "shared-case")
    assert shared["stages"][0] == {"id": "requirements", "name": "Requirements", "minutes": 7}


def test_roles_list_each_role_with_its_rounds(rig: Rig) -> None:
    response = rig.client.get("/api/roles")
    assert response.status_code == 200
    assert response.json() == {
        "roles": [
            {
                "id": "ai-engineering",
                "title": "Senior Software Engineer (AI engineering)",
                "levels": ["senior"],
                "rounds": [
                    {"name": "Coding", "problem_id": "token-budget"},
                    {"name": "System design", "problem_id": "shared-case"},
                ],
            }
        ]
    }


def test_a_session_starts_at_senior_unless_asked_and_says_its_level(rig: Rig) -> None:
    response = rig.client.post("/api/sessions", json={"problem_id": "shared-case"})
    assert response.json()["job_level"] == "senior"
    listed = rig.client.get("/api/sessions").json()["sessions"]
    assert listed[0]["job_level"] == "senior"


def test_a_level_the_role_does_not_offer_is_refused_and_writes_nothing(rig: Rig) -> None:
    response = rig.client.post(
        "/api/sessions", json={"problem_id": "shared-case", "job_level": "mid"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "refused"
    assert "mid" in response.json()["error"]["message"]
    assert rig.client.get("/api/sessions").json()["sessions"] == []


def test_starting_a_session_returns_the_first_stage_and_the_problem(rig: Rig) -> None:
    response = rig.client.post("/api/sessions", json={"problem_id": "token-budget"})
    assert response.status_code == 201
    body = response.json()
    assert body["problem"]["id"] == "token-budget"
    assert body["state"]["stage"] == "clarify"
    assert body["state"]["stage_ends_ms"] == 5 * MIN and body["state"]["elapsed_ms"] == 0
    assert body["state"]["session_ends_ms"] == 45 * MIN
    assert not {"deadline_mode", "grace_seconds", "overrun_warning"} & set(body["state"])
    assert rig.client.get(f"/api/sessions/{body['session_id']}").json() == body


def test_an_unknown_problem_is_a_404_in_the_error_shape(rig: Rig) -> None:
    response = rig.client.post("/api/sessions", json={"problem_id": "nope"})
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "unknown_problem", "message": "No such problem."}}


def test_an_unknown_session_is_a_404(rig: Rig) -> None:
    for path in ("", "/state", "/events"):
        response = rig.client.get(f"/api/sessions/nope{path}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "unknown_session"


def test_polling_the_state_moves_no_stage_and_ends_at_the_planned_time(rig: Rig) -> None:
    sid = rig.start("token-budget")
    rig.clock.advance(20 * MIN)
    state = rig.client.get(f"/api/sessions/{sid}/state").json()
    assert state["stage"] == "clarify" and state["elapsed_ms"] == 20 * MIN
    rig.clock.advance(25 * MIN)
    state = rig.client.get(f"/api/sessions/{sid}/state").json()
    assert state["ended"] is True and state["elapsed_ms"] == 45 * MIN


def test_a_checked_reply_has_no_deltas(tmp_path: Path) -> None:
    rig = Rig(tmp_path, ["Tell me about the load."], mode="checked")
    sid = rig.start()
    response = rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "Who are the users?"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    got = frames(response.text)
    assert [f["type"] for f in got] == ["accepted", "interviewer", "done"]
    assert got[0]["event"]["event"]["text"] == "Who are the users?"
    assert got[1]["event"]["event"] == {
        "kind": "turn",
        "at_ms": 0,
        "speaker": "interviewer",
        "text": "Tell me about the load.",
        "source": "typed",
        "corrects": None,
    }
    assert got[2]["state"]["stage"] == "requirements"
    assert got[1]["event"]["seq"] == got[0]["event"]["seq"] + 1


def test_a_streamed_reply_sends_deltas_and_then_the_recorded_reply(tmp_path: Path) -> None:
    rig = Rig(tmp_path, ["Tell me about the load."], mode="streamed")
    sid = rig.start()
    got = frames(
        rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "Who are the users?"}).text
    )
    types = [f["type"] for f in got]
    assert types == ["accepted", *["delta"] * 5, "interviewer", "done"]
    assert "".join(f["text"] for f in got if f["type"] == "delta").strip() == (
        "Tell me about the load."
    )


def test_deltas_are_dropped_in_checked_mode_even_if_the_interviewer_sends_them(
    tmp_path: Path,
) -> None:
    rig = Rig(tmp_path, [[Delta("Tell "), Said("Tell me.")]], mode="checked")
    sid = rig.start()
    got = frames(rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "Hello there"}).text)
    assert [f["type"] for f in got] == ["accepted", "interviewer", "done"]


def test_the_interviewer_can_offer_a_hint_and_then_give_it(tmp_path: Path) -> None:
    rig = Rig(tmp_path, [[OfferHint(), Said("Shall I help?")], [GiveHint(), Said("Here you go.")]])
    sid = rig.start("token-budget")
    first = frames(rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "I am stuck"}).text)
    assert [f["type"] for f in first] == ["accepted", "hint_offered", "interviewer", "done"]
    assert first[1]["event"]["event"]["topic"] == "hint_offer"
    assert first[-1]["state"]["hint_offer_open"] is True
    second = frames(rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "yes please"}).text)
    assert [f["type"] for f in second] == ["accepted", "hint", "interviewer", "done"]
    hint = second[1]["event"]["event"]
    assert hint["level"] == 1 and hint["text"] == PROBLEMS["token-budget"].hints[0].text
    assert second[-1]["state"]["hints_given"] == 1 and not second[-1]["state"]["hint_offer_open"]


def test_a_withheld_reply_records_the_fixed_line(tmp_path: Path) -> None:
    rig = Rig(tmp_path, [[Withheld("solution_leak")]])
    sid = rig.start()
    got = frames(rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "Show me"}).text)
    assert [f["type"] for f in got] == ["accepted", "withheld", "done"]
    assert got[1]["reason"] == "solution_leak"
    assert "Where would you start?" in got[1]["event"]["event"]["text"]


class _Broken:
    async def reply(self, ctx):  # type: ignore[no-untyped-def]
        raise RuntimeError("sk-secret-key-123 leaked in the message")
        yield  # pragma: no cover

    async def nudge(self, ctx):  # type: ignore[no-untyped-def]
        return
        yield  # pragma: no cover


def test_a_failing_interviewer_ends_the_stream_with_an_error_and_keeps_the_turn(
    tmp_path: Path,
) -> None:
    rig = Rig(tmp_path, interviewer=_Broken())
    sid = rig.start()
    response = rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "Hello there"})
    got = frames(response.text)
    assert [f["type"] for f in got] == ["accepted", "error", "done"]
    assert got[1]["error"]["code"] == "interviewer_failed"
    assert "sk-secret" not in response.text and "RuntimeError" not in response.text
    kept = rig.client.get(f"/api/sessions/{sid}/events").json()["events"]
    assert [e["event"]["kind"] for e in kept] == ["phase_entered", "turn"]


def test_a_refused_turn_is_a_plain_http_error_and_writes_nothing(rig: Rig) -> None:
    sid = rig.start()
    for text in ("   ", "x" * 20_001):
        response = rig.client.post(f"/api/sessions/{sid}/turn", json={"text": text})
        assert response.status_code == 422 and response.json()["error"]["code"] == "refused"
    assert len(rig.store.read(sid)) == 1  # type: ignore[arg-type]


def test_the_other_actions_return_the_recorded_event(rig: Rig) -> None:
    sid = rig.start("token-budget")
    code = rig.client.post(f"/api/sessions/{sid}/code", json={"code": "x = 1"})
    assert code.status_code == 201
    assert code.json()["event"] == {
        "kind": "code_snapshot",
        "at_ms": 0,
        "language": "python",
        "code": "x = 1",
    }
    run = rig.client.post(
        f"/api/sessions/{sid}/test-runs",
        json={"suite": "visible", "code_seq": code.json()["seq"], "passed": 2, "failed": 1},
    )
    assert run.status_code == 201 and run.json()["event"]["provenance"] == "browser"
    drawing = rig.client.post(f"/api/sessions/{sid}/diagram", json={"scene": {"elements": []}})
    assert drawing.status_code == 201 and drawing.json()["event"]["kind"] == "diagram"
    paste = rig.client.post(f"/api/sessions/{sid}/integrity", json={"signal": "paste", "chars": 40})
    assert paste.status_code == 201 and paste.json()["event"]["signal"] == "paste"


def test_the_event_list_can_start_after_a_seq(rig: Rig) -> None:
    sid = rig.start()
    rig.client.post(f"/api/sessions/{sid}/integrity", json={"signal": "focus_loss"})
    everything = rig.client.get(f"/api/sessions/{sid}/events").json()["events"]
    later = rig.client.get(f"/api/sessions/{sid}/events", params={"after": 1}).json()["events"]
    assert [e["seq"] for e in everything] == [1, 2] and [e["seq"] for e in later] == [2]


def test_advance_is_safe_to_repeat_and_end_is_final(rig: Rig) -> None:
    sid = rig.start("token-budget")
    first = rig.client.post(f"/api/sessions/{sid}/advance", json={"from_stage": "clarify"})
    again = rig.client.post(f"/api/sessions/{sid}/advance", json={"from_stage": "clarify"})
    assert first.json()["stage"] == again.json()["stage"] == "approach"
    ended = rig.client.post(f"/api/sessions/{sid}/end")
    assert ended.json()["ended"] is True and ended.json()["stage"] is None
    assert rig.client.post(f"/api/sessions/{sid}/end").json()["ended"] is True


def test_advancing_the_last_stage_is_refused(rig: Rig) -> None:
    sid = rig.start("token-budget")
    for stage in ("clarify", "approach", "code", "test"):
        rig.client.post(f"/api/sessions/{sid}/advance", json={"from_stage": stage})
    response = rig.client.post(f"/api/sessions/{sid}/advance", json={"from_stage": "wrap_up"})
    assert response.status_code == 422 and response.json()["error"]["code"] == "refused"


def test_everything_after_the_end_is_a_409(rig: Rig) -> None:
    sid = rig.start("token-budget")
    rig.client.post(f"/api/sessions/{sid}/end")
    calls = [
        ("turn", {"text": "one more thing"}),
        ("code", {"code": "x"}),
        ("diagram", {"scene": {}}),
        ("integrity", {"signal": "paste"}),
    ]
    for path, body in calls:
        response = rig.client.post(f"/api/sessions/{sid}/{path}", json=body)
        assert response.status_code == 409, path
        assert response.json()["error"]["code"] == "session_closed"
    assert len(rig.store.read(sid)) == 2  # type: ignore[arg-type]


def test_hidden_tests_are_locked(rig: Rig) -> None:
    sid = rig.start("token-budget")
    code = rig.client.post(f"/api/sessions/{sid}/code", json={"code": "x = 1"}).json()
    hidden = rig.client.post(
        f"/api/sessions/{sid}/test-runs",
        json={"suite": "hidden", "code_seq": code["seq"], "passed": 1, "failed": 0},
    )
    assert hidden.status_code == 403 and hidden.json()["error"]["code"] == "hidden_tests_locked"
    served = rig.client.get(f"/api/sessions/{sid}/hidden-tests")
    assert served.status_code == 403 and served.json()["error"]["code"] == "hidden_tests_locked"


def _advance_to(rig: Rig, sid: str, stage: str) -> None:
    """Move a token-budget session forward until it is in ``stage``."""
    order = [s.id for s in PROBLEMS["token-budget"].stages]
    for from_stage in order[: order.index(stage)]:
        moved = rig.client.post(f"/api/sessions/{sid}/advance", json={"from_stage": from_stage})
        assert moved.status_code == 200, moved.text


def test_a_problem_names_the_stage_after_which_its_hidden_tests_open(rig: Rig) -> None:
    listed = {p["id"]: p for p in rig.client.get("/api/problems").json()["problems"]}
    assert listed["token-budget"]["hidden_tests_stage"] == "test"
    assert listed["shared-case"]["hidden_tests_stage"] is None


def test_the_hidden_tests_open_when_the_test_stage_ends(rig: Rig) -> None:
    sid = rig.start("token-budget")
    _advance_to(rig, sid, "test")
    locked = rig.client.get(f"/api/sessions/{sid}/hidden-tests")
    assert locked.status_code == 403 and locked.json()["error"]["code"] == "hidden_tests_locked"
    _advance_to(rig, sid, "wrap_up")
    served = rig.client.get(f"/api/sessions/{sid}/hidden-tests")
    assert served.status_code == 200
    assert served.json() == {
        "suite": "hidden",
        "language": "python",
        "source": (FOLDER / "tests_hidden.py").read_text().replace("\r\n", "\n"),
    }
    assert rig.client.get(f"/api/sessions/{sid}/state").json()["hidden_tests_released"] is True
    code = rig.client.post(f"/api/sessions/{sid}/code", json={"code": "x = 1"}).json()
    run = rig.client.post(
        f"/api/sessions/{sid}/test-runs",
        json={"suite": "hidden", "code_seq": code["seq"], "passed": 16, "failed": 0},
    )
    assert run.status_code == 201
    assert run.json()["event"]["suite"] == "hidden"
    assert run.json()["event"]["provenance"] == "browser"


def test_the_hidden_tests_open_when_the_interview_ends_in_the_test_stage(rig: Rig) -> None:
    sid = rig.start("token-budget")
    _advance_to(rig, sid, "test")
    rig.client.post(f"/api/sessions/{sid}/end")
    assert rig.client.get(f"/api/sessions/{sid}/hidden-tests").status_code == 200


def test_the_end_opens_the_hidden_tests_and_takes_one_run_on_the_last_code(rig: Rig) -> None:
    sid = rig.start("token-budget")
    code = rig.client.post(f"/api/sessions/{sid}/code", json={"code": "x = 1"}).json()
    rig.client.post(f"/api/sessions/{sid}/end")
    assert rig.client.get(f"/api/sessions/{sid}/hidden-tests").status_code == 200
    body = {"suite": "hidden", "code_seq": code["seq"], "passed": 3, "failed": 13}
    first = rig.client.post(f"/api/sessions/{sid}/test-runs", json=body)
    assert first.status_code == 201
    second = rig.client.post(f"/api/sessions/{sid}/test-runs", json=body)
    assert second.status_code == 409 and second.json()["error"]["code"] == "session_closed"


def test_the_hidden_tests_route_refuses_a_bad_id_and_a_design_problem(rig: Rig) -> None:
    missing = rig.client.get("/api/sessions/nope/hidden-tests")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "unknown_session"
    design = rig.client.get(f"/api/sessions/{rig.start('shared-case')}/hidden-tests")
    assert design.status_code == 404 and design.json()["error"]["code"] == "no_tests"


def test_a_later_edit_does_not_change_an_earlier_hidden_result(rig: Rig) -> None:
    sid = rig.start("token-budget")
    _advance_to(rig, sid, "wrap_up")
    first = rig.client.post(f"/api/sessions/{sid}/code", json={"code": "a = 1"}).json()
    run = rig.client.post(
        f"/api/sessions/{sid}/test-runs",
        json={"suite": "hidden", "code_seq": first["seq"], "passed": 16, "failed": 0},
    ).json()
    rig.client.post(f"/api/sessions/{sid}/code", json={"code": "a = 2"})
    events = rig.client.get(f"/api/sessions/{sid}/events").json()["events"]
    kept = next(e for e in events if e["seq"] == run["seq"])
    assert kept == run
    assert next(e for e in events if e["seq"] == first["seq"])["event"]["code"] == "a = 1"


def test_reading_the_hidden_tests_writes_nothing(rig: Rig) -> None:
    sid = rig.start("token-budget")
    _advance_to(rig, sid, "wrap_up")
    before = len(rig.client.get(f"/api/sessions/{sid}/events").json()["events"])
    rig.client.get(f"/api/sessions/{sid}/hidden-tests")
    assert len(rig.client.get(f"/api/sessions/{sid}/events").json()["events"]) == before


def test_a_bad_body_lists_field_paths_and_does_not_echo_the_input(rig: Rig) -> None:
    sid = rig.start()
    response = rig.client.post(
        f"/api/sessions/{sid}/integrity", json={"signal": "my-secret-text", "extra": 1}
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert "signal" in error["message"] and "extra" in error["message"]
    assert "my-secret-text" not in response.text


def test_unknown_routes_and_methods_use_the_error_shape(rig: Rig) -> None:
    assert rig.client.get("/api/nothing").json()["error"]["code"] == "not_found"
    assert rig.client.delete("/api/health").json()["error"]["code"] == "method_not_allowed"


def test_an_unexpected_error_is_a_generic_500(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(*args: object, **kwargs: object) -> object:
        raise RuntimeError("sk-secret-key-123 at /home/someone/file.py")

    sid = rig.start()
    monkeypatch.setattr(rig.service, "state", explode)
    response = rig.client.get(f"/api/sessions/{sid}/state")
    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal", "message": "Something went wrong on the server."}
    }
    assert "sk-secret" not in response.text and "/home/" not in response.text


def test_a_session_started_over_http_can_be_read_back_as_events(rig: Rig) -> None:
    sid = rig.start("token-budget")
    rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "Can I assume ASCII?"})
    kinds = [
        e["event"]["kind"] for e in rig.client.get(f"/api/sessions/{sid}/events").json()["events"]
    ]
    assert kinds == ["phase_entered", "turn", "turn"]
    log = rig.store.read(sid)  # type: ignore[arg-type]
    assert isinstance(log[1].event, Turn) and log[1].event.speaker == "candidate"


def test_reading_the_state_with_1000_events_is_fast(rig: Rig) -> None:
    sid = rig.start("token-budget")
    for i in range(998):  # written straight to the store, so the setup stays quick
        rig.store.append(sid, Turn(at_ms=i, speaker="candidate", text=f"a thought {i}"))  # type: ignore[arg-type]
    timings = []
    for _ in range(10):
        begin = time.perf_counter()
        assert rig.client.get(f"/api/sessions/{sid}/state").status_code == 200
        timings.append(time.perf_counter() - begin)
    assert sorted(timings)[5] < 0.05


FOLDER = ROOT / "content" / "problems" / "token-budget"


def test_a_coding_problem_carries_the_starter_text_and_a_design_problem_null(rig: Rig) -> None:
    starter = (FOLDER / "starter.py").read_text()
    listed = {p["id"]: p for p in rig.client.get("/api/problems").json()["problems"]}
    assert listed["token-budget"]["starter_code"] == starter
    assert listed["shared-case"]["starter_code"] is None
    assert "\r" not in starter
    for pid, expected in (("token-budget", starter), ("shared-case", None)):
        created = rig.client.post("/api/sessions", json={"problem_id": pid}).json()
        assert created["problem"]["starter_code"] == expected
        got = rig.client.get(f"/api/sessions/{created['session_id']}").json()
        assert got["problem"]["starter_code"] == expected
        assert "tests_visible" not in got["problem"]


def test_the_visible_tests_come_from_the_start_and_after_the_end_and_write_nothing(
    rig: Rig,
) -> None:
    sid = rig.start("token-budget")
    before = rig.client.get(f"/api/sessions/{sid}/events").json()
    first = rig.client.get(f"/api/sessions/{sid}/visible-tests")
    assert first.status_code == 200
    assert first.json() == {
        "suite": "visible",
        "language": "python",
        "source": (FOLDER / "tests_visible.py").read_text(),
    }
    rig.client.post(f"/api/sessions/{sid}/end")
    after_end = rig.client.get(f"/api/sessions/{sid}/visible-tests")
    assert after_end.status_code == 200 and after_end.json() == first.json()
    events = rig.client.get(f"/api/sessions/{sid}/events").json()["events"]
    assert [e["event"]["kind"] for e in events][: len(before["events"])] == [
        e["event"]["kind"] for e in before["events"]
    ]
    assert not [e for e in events if e["event"]["kind"] == "test_run"]
    assert len(events) == len(before["events"]) + 1  # only the end


def test_the_visible_tests_route_refuses_a_bad_id_and_a_design_problem(rig: Rig) -> None:
    missing = rig.client.get("/api/sessions/nope/visible-tests")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "unknown_session"
    design = rig.client.get(f"/api/sessions/{rig.start('shared-case')}/visible-tests")
    assert design.status_code == 404
    assert design.json() == {"error": {"code": "no_tests", "message": "This problem has no tests."}}


def test_no_response_holds_a_line_of_the_solution_the_hidden_tests_or_a_wrong_solution(
    rig: Rig,
) -> None:
    shown = (FOLDER / "starter.py").read_text() + (FOLDER / "tests_visible.py").read_text()
    files = [
        FOLDER / "solution.py",
        FOLDER / "tests_hidden.py",
        *sorted((FOLDER / "wrong").glob("*.py")),
    ]
    secret = {
        line.strip()
        for path in files
        for line in path.read_text().splitlines()
        if len(line.strip()) > 30 and '"' not in line and "\\" not in line
    }
    secret = {line for line in secret if line not in shown}
    assert len(secret) > 10
    sid = rig.start("token-budget")
    rig.client.post(f"/api/sessions/{sid}/code", json={"code": "x = 1"})
    paths = [
        "/api/problems",
        f"/api/sessions/{sid}",
        f"/api/sessions/{sid}/state",
        f"/api/sessions/{sid}/events",
        f"/api/sessions/{sid}/visible-tests",
        f"/api/sessions/{sid}/hidden-tests",
    ]
    for path in paths:
        body = rig.client.get(path).text
        assert [line for line in secret if line in body] == [], path
    assert rig.client.get(f"/api/sessions/{sid}/hidden-tests").status_code == 403


def test_a_session_can_be_started_as_a_spoken_interview(rig: Rig) -> None:
    text = rig.client.post("/api/sessions", json={"problem_id": "shared-case"}).json()
    voice = rig.client.post("/api/sessions", json={"problem_id": "shared-case", "mode": "voice"})
    assert text["mode"] == "text"
    assert voice.status_code == 201 and voice.json()["mode"] == "voice"
    sid = voice.json()["session_id"]
    assert rig.client.get(f"/api/sessions/{sid}").json()["mode"] == "voice"
    bad = rig.client.post("/api/sessions", json={"problem_id": "shared-case", "mode": "video"})
    assert bad.status_code == 422


def test_a_turn_is_corrected_over_http_and_both_stay_in_the_log(rig: Rig) -> None:
    sid = rig.start()
    said = rig.service.candidate_turn(SessionId(sid), "a reran car stage", source="speech")
    fixed = rig.client.post(
        f"/api/sessions/{sid}/corrections", json={"seq": said.seq, "text": "a reranker stage"}
    )
    assert fixed.status_code == 201, fixed.text
    assert fixed.json()["event"] == {
        "kind": "turn",
        "at_ms": 0,
        "speaker": "candidate",
        "text": "a reranker stage",
        "source": "typed",
        "corrects": said.seq,
    }
    texts = [
        e["event"].get("text")
        for e in rig.client.get(f"/api/sessions/{sid}/events").json()["events"]
    ]
    assert texts[-2:] == ["a reran car stage", "a reranker stage"]


def test_a_correction_of_the_interviewer_or_an_unknown_turn_or_after_the_end_is_refused(
    rig: Rig,
) -> None:
    sid = rig.start()
    said = rig.service.candidate_turn(SessionId(sid), "hello")
    asked = rig.service.interviewer_turn(SessionId(sid), "What is the peak load?")
    for seq in (asked.seq, 999):
        response = rig.client.post(
            f"/api/sessions/{sid}/corrections", json={"seq": seq, "text": "new words"}
        )
        assert response.status_code == 422 and response.json()["error"]["code"] == "refused"
    rig.client.post(f"/api/sessions/{sid}/end")
    late = rig.client.post(
        f"/api/sessions/{sid}/corrections", json={"seq": said.seq, "text": "hello there"}
    )
    assert late.status_code == 409 and late.json()["error"]["code"] == "session_closed"


class _Recording:
    """Keeps the context it is handed and says nothing."""

    def __init__(self) -> None:
        self.given: list[TurnContext] = []

    async def reply(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        self.given.append(ctx)
        return
        yield  # pragma: no cover

    async def nudge(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        self.given.append(ctx)
        return
        yield  # pragma: no cover


@pytest.mark.parametrize(
    "path, body", [("turn", {"text": "Hello there"}), ("nudge", None)], ids=["turn", "nudge"]
)
def test_the_context_a_route_hands_the_interviewer(
    tmp_path: Path, path: str, body: dict[str, str] | None
) -> None:
    interviewer = _Recording()
    rig = Rig(tmp_path, mode="streamed", interviewer=interviewer)
    sid = SessionId(rig.start())
    rig.clock.advance(90_000)
    assert rig.client.post(f"/api/sessions/{sid}/{path}", json=body).status_code == 200
    logged = rig.store.read(sid)
    problem = PROBLEMS["shared-case"]
    assert interviewer.given == [
        TurnContext(
            session_id=sid,
            problem=problem,
            events=logged,
            state=state_from_events(logged, problem, 90_000),
            mode="streamed",
            elapsed_ms=90_000,
            spoken=False,
        )
    ]
