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


DS_SQL = ROOT / "content" / "problems" / "ds-second-week"
DS_CODING = ROOT / "content" / "problems" / "ds-test-conversion"


def test_the_data_scientist_problems_give_the_same_results_in_pyodide(tmp_path: Path) -> None:
    assert node is not None, "Node is required for this test"
    sql_cases = {f"sql-{q}": q for q in ("solution.sql", "starter.sql")} | {
        f"sql-wrong-{p.stem}": f"wrong/{p.name}" for p in sorted((DS_SQL / "wrong").glob("*.sql"))
    }
    coding_cases = {"coding-solution": DS_CODING / "solution.py"} | {
        f"coding-wrong-{p.stem}": p for p in sorted((DS_CODING / "wrong").glob("*.py"))
    }
    manifest = [
        {
            "name": name,
            "solution": str(DS_SQL / query),
            "tests": str(DS_SQL / "tests_hidden.py"),
            "packages": ["duckdb"],
            "language": "sql",
            "data": str(DS_SQL / "data.sql"),
        }
        for name, query in sql_cases.items()
    ] + [
        {
            "name": name,
            "solution": str(path),
            "tests": str(DS_CODING / "tests_hidden.py"),
            "packages": ["pandas"],
        }
        for name, path in coding_cases.items()
    ]
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), "utf-8")
    done = subprocess.run(  # noqa: S603
        [node, str(PYODIDE / "run.mjs"), str(manifest_path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    )
    pyodide = json.loads(done.stdout)
    for name, query in sql_cases.items():
        assert pyodide["results"][name] == run_sql_problem(DS_SQL, query, "tests_hidden.py"), name
    for name, path in coding_cases.items():
        assert pyodide["results"][name] == run(path, DS_CODING / "tests_hidden.py"), name


DA_SQL = ROOT / "content" / "problems" / "da-store-revenue"


def test_the_data_analyst_sql_problem_gives_the_same_results_in_pyodide(tmp_path: Path) -> None:
    assert node is not None, "Node is required for this test"
    cases = {f"da-{q}": q for q in ("solution.sql", "starter.sql")} | {
        f"da-wrong-{p.stem}": f"wrong/{p.name}" for p in sorted((DA_SQL / "wrong").glob("*.sql"))
    }
    manifest = [
        {
            "name": name,
            "solution": str(DA_SQL / query),
            "tests": str(DA_SQL / "tests_hidden.py"),
            "packages": ["duckdb"],
            "language": "sql",
            "data": str(DA_SQL / "data.sql"),
        }
        for name, query in cases.items()
    ]
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), "utf-8")
    done = subprocess.run(  # noqa: S603
        [node, str(PYODIDE / "run.mjs"), str(manifest_path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    )
    pyodide = json.loads(done.stdout)
    for name, query in cases.items():
        assert pyodide["results"][name] == run_sql_problem(DA_SQL, query, "tests_hidden.py"), name


SE_CODING = ROOT / "content" / "problems" / "se-rate-limit"


def test_the_software_engineer_coding_problem_gives_the_same_results_in_pyodide(
    tmp_path: Path,
) -> None:
    """It loads no package, so it runs in plain Pyodide, as the AI engineering problem does."""
    assert node is not None, "Node is required for this test"
    cases = {"se-solution": SE_CODING / "solution.py", "se-starter": SE_CODING / "starter.py"} | {
        f"se-wrong-{p.stem}": p for p in sorted((SE_CODING / "wrong").glob("*.py"))
    }
    manifest = [
        {"name": name, "solution": str(path), "tests": str(SE_CODING / "tests_hidden.py")}
        for name, path in cases.items()
    ]
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), "utf-8")
    done = subprocess.run(  # noqa: S603
        [node, str(PYODIDE / "run.mjs"), str(manifest_path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    )
    pyodide = json.loads(done.stdout)
    assert pyodide["packages"] == []
    for name, path in cases.items():
        assert pyodide["results"][name] == run(path, SE_CODING / "tests_hidden.py"), name
