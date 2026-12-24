"""An SQL problem: the candidate writes SQL, and Python tests run it on DuckDB."""

import shutil
from pathlib import Path

import pytest
from content_helpers import run_sql_problem
from fastapi.testclient import TestClient

from interviewloop.api.parts import AppParts
from interviewloop.content_format import ContentError, load_candidate_files, load_pair, round_type
from interviewloop.events import EventStore
from interviewloop.interviewer.scripted import ScriptedInterviewer
from interviewloop.main import create_app
from interviewloop.session import FakeClock, SessionService

SAMPLE = Path(__file__).parent / "sample_sql"


def test_an_sql_round_has_an_sql_editor_and_needs_duckdb() -> None:
    sql = round_type("sql")
    assert (sql.code_files, sql.board, sql.checks_numbers) == (True, False, False)
    assert (sql.code_language, sql.starter_file, sql.packages) == (
        "sql",
        "starter.sql",
        ("duckdb",),
    )
    assert sql.spoken_name == "SQL interview"
    assert round_type("coding").starter_file == "starter.py"


def test_an_sql_problem_loads_with_its_query_and_its_tables() -> None:
    problem, rubric = load_pair(SAMPLE)
    assert problem.interview_type == "sql" and rubric.interview_type == "sql"
    files = load_candidate_files(SAMPLE, "sql")
    assert files.starter_code == "select name\nfrom members;\n"
    assert files.data_sql is not None and "create table loans" in files.data_sql
    assert files.visible_tests is not None and files.hidden_tests is not None


def test_a_coding_problem_has_no_tables() -> None:
    root = Path(__file__).parents[2] / "content" / "problems" / "token-budget"
    assert load_candidate_files(root, "coding").data_sql is None


def test_an_sql_problem_without_duckdb_fails(tmp_path: Path) -> None:
    shutil.copytree(SAMPLE, tmp_path / "s")
    path = tmp_path / "s" / "problem.toml"
    path.write_text(path.read_text().replace('packages = ["duckdb"]\n', ""))
    with pytest.raises(ContentError, match="an sql problem needs packages"):
        load_pair(tmp_path / "s")


def test_an_sql_problem_without_its_tables_fails(tmp_path: Path) -> None:
    shutil.copytree(SAMPLE, tmp_path / "s")
    (tmp_path / "s" / "data.sql").unlink()
    with pytest.raises(ContentError, match="data.sql: a sql problem needs this file"):
        load_candidate_files(tmp_path / "s", "sql")


def test_an_sql_problem_with_python_starter_code_fails(tmp_path: Path) -> None:
    shutil.copytree(SAMPLE, tmp_path / "s")
    (tmp_path / "s" / "starter.py").write_text("x = 1\n")
    with pytest.raises(ContentError, match="starter.py"):
        load_candidate_files(tmp_path / "s", "sql")


def test_a_coding_problem_with_tables_fails(tmp_path: Path) -> None:
    source = Path(__file__).parents[2] / "content" / "problems" / "token-budget"
    shutil.copytree(source, tmp_path / "c")
    (tmp_path / "c" / "data.sql").write_text("create table t (a integer);\n")
    with pytest.raises(ContentError, match="data.sql"):
        load_candidate_files(tmp_path / "c", "coding")


def test_the_reference_query_passes_and_the_starter_fails() -> None:
    hidden = run_sql_problem(SAMPLE, "solution.sql", "tests_hidden.py")
    assert (hidden["passed"], hidden["failed"], hidden["error"]) == (2, 0, None)
    visible = run_sql_problem(SAMPLE, "starter.sql", "tests_visible.py")
    assert (visible["passed"], visible["failed"]) == (1, 1)
    assert visible["failures"] == ["test_each_row_has_a_name_and_a_count"]


def test_a_run_shows_the_first_rows_of_the_query() -> None:
    result = run_sql_problem(SAMPLE, "solution.sql", "tests_visible.py")
    assert result["preview"] == {
        "columns": ["name", "loans"],
        "rows": [["ana", "3"], ["ben", "1"], ["cy", "0"]],
        "truncated": False,
        "error": None,
    }


def test_a_query_that_does_not_run_fails_its_tests_and_shows_why(tmp_path: Path) -> None:
    shutil.copytree(SAMPLE, tmp_path / "s")
    (tmp_path / "s" / "starter.sql").write_text("select nme from members;\n")
    result = run_sql_problem(tmp_path / "s", "starter.sql", "tests_visible.py")
    assert (result["passed"], result["failed"], result["error"]) == (0, 2, None)
    preview = result["preview"]
    assert preview["rows"] == [] and "nme" in preview["error"]


def test_the_problem_list_shows_the_tables_of_an_sql_problem(tmp_path: Path) -> None:
    problem, _ = load_pair(SAMPLE)
    service = SessionService(EventStore(tmp_path / "e.db"), FakeClock(0), {problem.id: problem})
    files = load_candidate_files(SAMPLE, "sql")
    parts = AppParts(
        service=service,
        problems={problem.id: problem},
        interviewer=ScriptedInterviewer(["Go on."]),
        files={problem.id: files},
    )
    client = TestClient(create_app(parts), base_url="http://127.0.0.1")
    listed = client.get("/api/problems").json()["problems"][0]
    assert listed["interview_type"] == "sql"
    assert listed["data_sql"] == files.data_sql
    assert listed["starter_code"] == "select name\nfrom members;\n"
    assert listed["packages"] == ["duckdb"]
    session = client.post("/api/sessions", json={"problem_id": problem.id}).json()
    sid = session["session_id"]
    snapshot = client.post(
        f"/api/sessions/{sid}/code", json={"code": "select 1;", "language": "sql"}
    )
    assert snapshot.status_code == 201 and snapshot.json()["event"]["language"] == "sql"
    visible = client.get(f"/api/sessions/{sid}/visible-tests").json()
    assert visible["language"] == "python"
