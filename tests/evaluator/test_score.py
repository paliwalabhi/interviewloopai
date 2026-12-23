import json
from pathlib import Path

import pytest

from interviewloop.evaluator.score import main
from interviewloop.evaluator.session_file import SessionFileError, load_session_file

FIXTURES = Path(__file__).parent / "fixtures"
SESSION = FIXTURES / "session.json"
FINDINGS = FIXTURES / "findings.json"
PROBLEM = FIXTURES / "problem"


def test_a_session_file_gets_numbered_events() -> None:
    meta, events = load_session_file(SESSION)
    assert meta.problem_id == "mini-coding"
    assert [e.seq for e in events] == [1, 2, 3, 4, 5, 6, 7]


def test_a_bad_session_file_names_the_problem(tmp_path: Path) -> None:
    bad = tmp_path / "s.json"
    bad.write_text(json.dumps({"meta": {}, "events": []}))
    with pytest.raises(SessionFileError, match="meta"):
        load_session_file(bad)
    bad.write_text("not json")
    with pytest.raises(SessionFileError, match="s.json"):
        load_session_file(bad)


def test_the_command_prints_the_levels_worked_out_by_hand(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main([str(SESSION), str(FINDINGS), str(PROBLEM)]) == 0
    assert capsys.readouterr().out == (FIXTURES / "expected.txt").read_text()


def test_the_command_scores_a_mid_level_session_with_the_mid_level_rubric(
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = Path(__file__).parents[2]
    name = "pm-saying-no-mid-mid"
    session = root / "fixtures" / "product-manager" / "sessions" / f"{name}.json"
    labels = root / "fixtures" / "product-manager" / "labels" / f"{name}.json"
    problem = root / "content" / "problems" / "pm-saying-no"
    assert main([str(session), str(labels), str(problem)]) == 0
    assert "quotes: ok" in capsys.readouterr().out


def test_a_false_quote_stops_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    findings = json.loads(FINDINGS.read_text())
    findings["signals"]["a_ask"]["evidence"][0]["quote"] = "I will use a priority queue here"
    path = tmp_path / "f.json"
    path.write_text(json.dumps(findings))
    assert main([str(SESSION), str(path), str(PROBLEM)]) == 1
    out = capsys.readouterr()
    assert "signals.a_ask" in out.err
    assert "not_found" in out.err


def test_findings_that_do_not_match_the_rubric_stop_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    findings = json.loads(FINDINGS.read_text())
    del findings["signals"]["t_edge"]
    path = tmp_path / "f.json"
    path.write_text(json.dumps(findings))
    assert main([str(SESSION), str(path), str(PROBLEM)]) == 1
    assert "t_edge" in capsys.readouterr().err


def test_a_paste_in_the_session_is_shown_and_does_not_change_levels(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session = json.loads(SESSION.read_text())
    session["events"] = [e for e in session["events"] if e["kind"] != "integrity_signal"]
    path = tmp_path / "s.json"
    path.write_text(json.dumps(session))
    assert main([str(path), str(FINDINGS), str(PROBLEM)]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[:3] == (FIXTURES / "expected.txt").read_text().splitlines()[:3]
    assert "paste 0" in out


def test_three_findings_files_are_combined(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(SESSION), str(FINDINGS), str(FINDINGS), str(FINDINGS), str(PROBLEM)]) == 0
    out = capsys.readouterr().out
    assert "approach: level 2 (confidence high; runs 2, 2, 2)" in out


def test_wrong_number_of_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(SESSION)]) == 2
    assert "usage" in capsys.readouterr().err
    assert main([str(SESSION), str(FINDINGS), str(FINDINGS), str(PROBLEM)]) == 2
