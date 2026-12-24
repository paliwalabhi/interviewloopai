"""A problem that uses a Pyodide package gives the same results in CPython and in Pyodide.

The Pyodide runner loads the package from web/pyodide-packages/, the files that
scripts/task.sh install fetched and checked, never from the network.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from content_helpers import ROOT, run, run_sql_problem

PYODIDE = ROOT / "tools" / "pyodide"
SAMPLE = ROOT / "tests" / "content_format" / "sample_duckdb"
REQUIRED = os.environ.get("REQUIRE_PYODIDE") == "1"
node = shutil.which("node")
ready = node is not None and (PYODIDE / "node_modules" / "pyodide").is_dir()

if not ready and not REQUIRED:
    pytest.skip(
        "Node or tools/pyodide/node_modules is missing. Run scripts/task.sh install, "
        "or scripts/task.sh test-content to make this test required.",
        allow_module_level=True,
    )


def test_pyodide_loads_duckdb_and_agrees_with_cpython(tmp_path: Path) -> None:
    assert node is not None, "Node is required for this test"
    cases = {
        "reference-visible": (SAMPLE / "solution.py", SAMPLE / "tests_visible.py"),
        "reference-hidden": (SAMPLE / "solution.py", SAMPLE / "tests_hidden.py"),
        "starter-visible": (SAMPLE / "starter.py", SAMPLE / "tests_visible.py"),
    }
    manifest = [
        {"name": name, "solution": str(sol), "tests": str(tests), "packages": ["duckdb"]}
        for name, (sol, tests) in cases.items()
    ]
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), "utf-8")
    done = subprocess.run(  # noqa: S603
        [node, str(PYODIDE / "run.mjs"), str(manifest_path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=180,
    )
    pyodide = json.loads(done.stdout)
    assert pyodide["packages"] == ["duckdb"]
    for name, (sol, tests) in cases.items():
        assert pyodide["results"][name] == run(sol, tests), name
    assert pyodide["results"]["starter-visible"]["failed"] == 1


SQL = ROOT / "tests" / "content_format" / "sample_sql"


def test_pyodide_runs_an_sql_problem_as_cpython_does(tmp_path: Path) -> None:
    assert node is not None, "Node is required for this test"
    cases = {
        "sql-reference-hidden": ("solution.sql", "tests_hidden.py"),
        "sql-reference-visible": ("solution.sql", "tests_visible.py"),
        "sql-starter-visible": ("starter.sql", "tests_visible.py"),
    }
    manifest = [
        {
            "name": name,
            "solution": str(SQL / query),
            "tests": str(SQL / tests),
            "packages": ["duckdb"],
            "language": "sql",
            "data": str(SQL / "data.sql"),
        }
        for name, (query, tests) in cases.items()
    ]
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), "utf-8")
    done = subprocess.run(  # noqa: S603
        [node, str(PYODIDE / "run.mjs"), str(manifest_path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=180,
    )
    pyodide = json.loads(done.stdout)
    for name, (query, tests) in cases.items():
        assert pyodide["results"][name] == run_sql_problem(SQL, query, tests), name
    assert pyodide["results"]["sql-starter-visible"]["failed"] == 1


PANDAS = ROOT / "tests" / "content_format" / "sample_pandas"


def test_pyodide_loads_pandas_and_agrees_with_cpython(tmp_path: Path) -> None:
    assert node is not None, "Node is required for this test"
    cases = {
        "pandas-reference-visible": (PANDAS / "solution.py", PANDAS / "tests_visible.py"),
        "pandas-reference-hidden": (PANDAS / "solution.py", PANDAS / "tests_hidden.py"),
        "pandas-starter-visible": (PANDAS / "starter.py", PANDAS / "tests_visible.py"),
    }
    manifest = [
        {"name": name, "solution": str(sol), "tests": str(tests), "packages": ["pandas"]}
        for name, (sol, tests) in cases.items()
    ]
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), "utf-8")
    done = subprocess.run(  # noqa: S603
        [node, str(PYODIDE / "run.mjs"), str(manifest_path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=240,
    )
    pyodide = json.loads(done.stdout)
    assert pyodide["packages"] == ["pandas"]
    for name, (sol, tests) in cases.items():
        assert pyodide["results"][name] == run(sol, tests), name
    assert pyodide["results"]["pandas-starter-visible"]["failed"] == 1
