"""A behavioural problem is talk only, and no rubric scores how a candidate sounds."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from interviewloop.api.parts import AppParts
from interviewloop.content_format import ContentError, load_candidate_files, load_pair, round_type
from interviewloop.events import EventStore
from interviewloop.interviewer.scripted import ScriptedInterviewer
from interviewloop.main import create_app
from interviewloop.session import FakeClock, SessionService

SAMPLE = Path(__file__).parent / "sample_behavioural"


def test_a_behavioural_round_has_no_editor_no_board_and_no_number_checks() -> None:
    entry = round_type("behavioural")
    assert (entry.code_files, entry.board, entry.checks_numbers) == (False, False, False)
    assert entry.spoken_name == "behavioural interview"


def test_a_behavioural_problem_and_its_rubric_load() -> None:
    problem, rubric = load_pair(SAMPLE)
    assert problem.interview_type == "behavioural" == rubric.interview_type


@pytest.mark.parametrize(
    "question",
    [
        "Did the candidate sound confident?",
        "Was the candidate's tone positive?",
        "Did the candidate show enthusiasm?",
    ],
)
def test_a_signal_about_how_the_candidate_sounds_fails_to_load(
    tmp_path: Path, question: str
) -> None:
    shutil.copytree(SAMPLE, tmp_path / "b")
    path = tmp_path / "b" / "rubric.toml"
    text = path.read_text().replace(
        "Did the candidate say what they themselves did, not only what the team did?", question
    )
    path.write_text(text)
    with pytest.raises(ContentError, match="how the candidate sounds"):
        load_pair(tmp_path / "b")


def test_a_behavioural_interview_runs_end_to_end_with_a_scripted_interviewer(
    tmp_path: Path,
) -> None:
    problem, _ = load_pair(SAMPLE)
    service = SessionService(EventStore(tmp_path / "e.db"), FakeClock(0), {problem.id: problem})
    parts = AppParts(
        service=service,
        problems={problem.id: problem},
        interviewer=ScriptedInterviewer(["What did you do first?"]),
        files={problem.id: load_candidate_files(SAMPLE, "behavioural")},
    )
    client = TestClient(create_app(parts), base_url="http://127.0.0.1")
    sid = client.post("/api/sessions", json={"problem_id": problem.id}).json()["session_id"]
    reply = client.post(
        f"/api/sessions/{sid}/turn", json={"text": "Last spring our launch slipped."}
    )
    assert reply.status_code == 200 and "What did you do first?" in reply.text
    assert client.post(f"/api/sessions/{sid}/end").status_code == 200
