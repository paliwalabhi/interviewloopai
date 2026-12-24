"""A case problem loads as a conversation with the board, and runs end to end."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from interviewloop.api.parts import AppParts
from interviewloop.content_format import ContentError, load_candidate_files, load_pair
from interviewloop.events import EventStore
from interviewloop.interviewer.scripted import ScriptedInterviewer
from interviewloop.main import create_app
from interviewloop.session import FakeClock, SessionService

SAMPLE = Path(__file__).parent / "sample_case"


def test_a_case_problem_and_its_rubric_load() -> None:
    problem, rubric = load_pair(SAMPLE)
    assert problem.interview_type == "case" and rubric.interview_type == "case"
    assert problem.facts and load_candidate_files(SAMPLE, "case").starter_code is None


def test_a_case_problem_with_starter_code_fails(tmp_path: Path) -> None:
    shutil.copytree(SAMPLE, tmp_path / "c")
    (tmp_path / "c" / "starter.py").write_text("def f(): ...\n")
    with pytest.raises(ContentError, match="a case problem must not have starter.py"):
        load_candidate_files(tmp_path / "c", "case")


def test_a_case_problem_with_reference_ranges_fails(tmp_path: Path) -> None:
    shutil.copytree(SAMPLE, tmp_path / "c")
    text = (tmp_path / "c" / "problem.toml").read_text()
    text += '\n[[reference_ranges]]\nlabel = "orders"\nlow = 1\nhigh = 2\nunit = "1/week"\n'
    (tmp_path / "c" / "problem.toml").write_text(text)
    with pytest.raises(ContentError, match="case problems do not check stated numbers"):
        load_pair(tmp_path / "c")


def test_a_case_interview_runs_end_to_end_with_a_scripted_interviewer(tmp_path: Path) -> None:
    problem, _ = load_pair(SAMPLE)
    service = SessionService(EventStore(tmp_path / "e.db"), FakeClock(0), {problem.id: problem})
    parts = AppParts(
        service=service,
        problems={problem.id: problem},
        interviewer=ScriptedInterviewer(["Where did the drop happen?"]),
        files={problem.id: load_candidate_files(SAMPLE, "case")},
    )
    client = TestClient(create_app(parts), base_url="http://127.0.0.1")
    started = client.post("/api/sessions", json={"problem_id": problem.id})
    assert started.status_code == 201
    body = started.json()
    assert body["problem"]["interview_type"] == "case"
    assert body["problem"]["starter_code"] is None
    sid = body["session_id"]
    reply = client.post(f"/api/sessions/{sid}/turn", json={"text": "Is it one city or all?"})
    assert reply.status_code == 200 and "Where did the drop happen?" in reply.text
    assert client.post(f"/api/sessions/{sid}/end").status_code == 200
