"""Try again, feedback on an interview, and the export a tester sends the owner."""

import json
from pathlib import Path

import pytest
from test_scoring_routes import GOOD, Rig, close_clients, model  # noqa: F401

from interviewloop.cli import main
from interviewloop.events import SessionId, Turn


def scored(tmp_path: Path) -> Rig:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    rig.end_and_evaluate()
    assert rig.wait()["status"] == "evaluated"
    return rig


def candidate_texts(rig: Rig) -> list[str]:
    return [
        e.event.text
        for e in rig.service.events(SessionId(rig.sid))
        if isinstance(e.event, Turn) and e.event.speaker == "candidate"
    ]


def test_try_again_starts_the_same_problem_as_a_new_attempt(tmp_path: Path) -> None:
    rig = scored(tmp_path)
    response = rig.client.post(f"/api/sessions/{rig.sid}/retry")
    assert response.status_code == 201, response.text
    again = response.json()
    assert again["session_id"] != rig.sid
    assert again["problem"]["id"] == rig.service.meta(SessionId(rig.sid)).problem_id
    assert rig.service.meta(SessionId(again["session_id"])).retry_of == rig.sid
    listed = rig.client.get("/api/sessions").json()["sessions"]
    assert [(s["session_id"], s["retry_of"]) for s in listed] == [
        (again["session_id"], rig.sid),
        (rig.sid, None),
    ]
    assert rig.client.post("/api/sessions/no-such-session/retry").status_code == 404


def test_feedback_is_a_rating_from_1_to_5_and_words(tmp_path: Path) -> None:
    rig = scored(tmp_path)
    url = f"/api/sessions/{rig.sid}/feedback"
    saved = rig.client.post(url, json={"rating": 4, "text": "The redirect helped."})
    assert saved.status_code == 201, saved.text
    assert saved.json()["rating"] == 4 and saved.json()["text"] == "The redirect helped."
    for bad in (
        {"rating": 0, "text": ""},
        {"rating": 6, "text": ""},
        {"rating": 3, "text": "x" * 5001},
    ):
        assert rig.client.post(url, json=bad).status_code == 422
    assert (
        rig.client.post(
            "/api/sessions/no-such-session/feedback", json={"rating": 3, "text": ""}
        ).status_code
        == 404
    )


def test_the_export_holds_levels_disputes_and_feedback_and_no_transcript_or_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secrets = {
        "GEMINI_API_KEY": "gemini-secret-value",
        "ANTHROPIC_API_KEY": "anthropic-secret-value",
    }
    for name, value in secrets.items():
        monkeypatch.setenv(name, value)
    rig = scored(tmp_path)
    rig.client.post(f"/api/sessions/{rig.sid}/feedback", json={"rating": 5, "text": "Useful."})
    rig.client.post(
        f"/api/sessions/{rig.sid}/score-disputes", json={"dimension_id": None, "reason": "Too low."}
    )
    response = rig.client.get("/api/export")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    body = response.text
    for value in secrets.values():
        assert value not in body
    for text in candidate_texts(rig):
        assert text not in body
    data = json.loads(body)
    assert data["transcripts_included"] is False
    (session,) = data["sessions"]
    card = rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()
    assert session["levels"] == {d["id"]: d["level"] for d in card["dimensions"]}
    assert session["problem_id"] and session["transcript"] is None
    assert [f["rating"] for f in session["feedback"]] == [5]
    assert [d["reason"] for d in session["disputes"]] == ["Too low."]


def test_the_transcript_is_in_the_export_only_when_asked_for(tmp_path: Path) -> None:
    rig = scored(tmp_path)
    data = rig.client.get("/api/export?transcripts=true").json()
    assert data["transcripts_included"] is True
    said = [t["text"] for t in data["sessions"][0]["transcript"] if t["speaker"] == "candidate"]
    assert said == candidate_texts(rig)


def test_the_export_command_writes_the_same_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rig = scored(tmp_path)
    out = tmp_path / "export.json"
    assert main(["export", "--db", str(tmp_path / "e.db"), "--out", str(out)]) == 0
    data = json.loads(out.read_text())
    assert [s["session_id"] for s in data["sessions"]] == [rig.sid]
    assert data["transcripts_included"] is False
    assert str(out) in capsys.readouterr().out
