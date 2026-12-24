"""A problem names the Pyodide packages its code needs, from a fixed list."""

import json
import shutil
from pathlib import Path
from typing import get_args

import pytest
from content_helpers import run
from fastapi.testclient import TestClient

from interviewloop.api.parts import AppParts
from interviewloop.content_format import (
    ContentError,
    PyodidePackage,
    load_candidate_files,
    load_pair,
)
from interviewloop.events import EventStore
from interviewloop.interviewer.scripted import ScriptedInterviewer
from interviewloop.main import create_app
from interviewloop.session import FakeClock, SessionService

ROOT = Path(__file__).parents[2]
SAMPLE = Path(__file__).parent / "sample_duckdb"


def test_a_problem_that_names_duckdb_loads_with_it() -> None:
    problem, _ = load_pair(SAMPLE)
    assert problem.packages == ("duckdb",)


def test_a_problem_names_no_package_by_default() -> None:
    problem, _ = load_pair(ROOT / "content" / "problems" / "token-budget")
    assert problem.packages == ()


def test_cpython_runs_the_sample_with_duckdb() -> None:
    """The problem tests run in CPython too, so duckdb is a dev dependency on every version."""
    assert run(SAMPLE / "solution.py", SAMPLE / "tests_hidden.py") == {
        "passed": 2,
        "failed": 0,
        "failures": [],
        "error": None,
    }


PANDAS = Path(__file__).parent / "sample_pandas"


def test_a_problem_can_name_pandas_and_its_tests_run_in_cpython() -> None:
    problem, _ = load_pair(PANDAS)
    assert problem.packages == ("pandas",)
    assert run(PANDAS / "solution.py", PANDAS / "tests_hidden.py")["failed"] == 0
    visible = run(PANDAS / "starter.py", PANDAS / "tests_visible.py")
    assert (visible["passed"], visible["failed"]) == (1, 1)


def test_an_unknown_package_fails_to_load(tmp_path: Path) -> None:
    shutil.copytree(SAMPLE, tmp_path / "p")
    path = tmp_path / "p" / "problem.toml"
    path.write_text(path.read_text().replace('["duckdb"]', '["numpy"]'))
    with pytest.raises(ContentError, match="packages"):
        load_pair(tmp_path / "p")


def test_a_package_named_twice_fails_to_load(tmp_path: Path) -> None:
    shutil.copytree(SAMPLE, tmp_path / "p")
    path = tmp_path / "p" / "problem.toml"
    path.write_text(path.read_text().replace('["duckdb"]', '["duckdb", "duckdb"]'))
    with pytest.raises(ContentError, match="duckdb"):
        load_pair(tmp_path / "p")


def test_the_fetch_list_is_the_list_problems_may_name() -> None:
    """scripts/task.sh install fetches the packages in this file, so a problem can name only
    a package that the install serves."""
    listed = json.loads((ROOT / "tools" / "pyodide" / "packages.json").read_text("utf-8"))
    assert listed == sorted(get_args(PyodidePackage))


def test_the_problem_list_says_which_packages_a_problem_loads(tmp_path: Path) -> None:
    problem, _ = load_pair(SAMPLE)
    service = SessionService(EventStore(tmp_path / "e.db"), FakeClock(0), {problem.id: problem})
    parts = AppParts(
        service=service,
        problems={problem.id: problem},
        interviewer=ScriptedInterviewer(["Go on."]),
        files={problem.id: load_candidate_files(SAMPLE, "coding")},
    )
    client = TestClient(create_app(parts), base_url="http://127.0.0.1")
    listed = client.get("/api/problems").json()["problems"]
    assert [p["packages"] for p in listed] == [["duckdb"]]
