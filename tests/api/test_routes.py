import time
from pathlib import Path

import pytest
from api_helpers import PROBLEMS, ROOT, Rig, frames

from interviewloop.events import Turn
from interviewloop.interviewer.types import (
    Delta,
    GiveHint,
    OfferHint,
    Said,
    Withheld,
)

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


def test_starting_a_session_returns_the_first_stage_and_the_problem(rig: Rig) -> None:
    response = rig.client.post("/api/sessions", json={"problem_id": "token-budget"})
    assert response.status_code == 201
    body = response.json()
    assert body["problem"]["id"] == "token-budget"
    assert body["state"]["stage"] == "clarify"
    assert body["state"]["stage_ends_ms"] == 5 * MIN and body["state"]["elapsed_ms"] == 0
    assert body["state"]["deadline_mode"] == "auto"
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


def test_polling_the_state_moves_an_overdue_stage_on(rig: Rig) -> None:
    sid = rig.start("token-budget")
    rig.clock.advance(6 * MIN)
    state = rig.client.get(f"/api/sessions/{sid}/state").json()
    assert state["stage"] == "approach" and state["elapsed_ms"] == 6 * MIN
    assert state["stage_ends_ms"] == 12 * MIN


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


def test_a_coding_problem_carries_its_starter_code_and_visible_tests(rig: Rig) -> None:
    folder = ROOT / "content" / "problems" / "token-budget"
    problems = {p["id"]: p for p in rig.client.get("/api/problems").json()["problems"]}
    coding = problems["token-budget"]
    assert coding["starter_code"] == (folder / "starter.py").read_text()
    assert coding["tests_visible"] == (folder / "tests_visible.py").read_text()
    assert "def fit_messages" in coding["starter_code"]
    assert "def test_" in coding["tests_visible"]


def test_the_hidden_tests_and_the_solution_are_not_in_any_problem_response(rig: Rig) -> None:
    folder = ROOT / "content" / "problems" / "token-budget"
    shown = (folder / "starter.py").read_text() + (folder / "tests_visible.py").read_text()
    secret = [
        line.strip()
        for name in ("solution.py", "tests_hidden.py")
        for line in (folder / name).read_text().splitlines()
        if len(line.strip()) > 30 and '"' not in line and "\\" not in line
    ]
    secret = [line for line in secret if line not in shown]
    assert len(secret) > 10
    sid = rig.start("token-budget")
    for body in (rig.client.get("/api/problems").text, rig.client.get(f"/api/sessions/{sid}").text):
        assert [line for line in secret if line in body] == []


def test_a_design_problem_sends_empty_starter_and_tests(rig: Rig) -> None:
    sid = rig.start("shared-case")
    problem = rig.client.get(f"/api/sessions/{sid}").json()["problem"]
    assert problem["starter_code"] == "" and problem["tests_visible"] == ""
    created = rig.client.post("/api/sessions", json={"problem_id": "token-budget"}).json()
    assert created["problem"]["starter_code"].startswith("from collections")


def test_the_visible_tests_are_there_from_the_start_while_the_hidden_ones_are_locked(
    rig: Rig,
) -> None:
    sid = rig.start("token-budget")
    assert rig.client.get(f"/api/sessions/{sid}").json()["problem"]["tests_visible"]
    assert rig.client.get(f"/api/sessions/{sid}/hidden-tests").status_code == 403
