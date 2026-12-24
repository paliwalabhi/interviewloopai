"""Paths and the runner, shared by the content tests."""

import importlib.util
from pathlib import Path
from typing import Any, Protocol

ROOT = Path(__file__).parents[1]
PROBLEM = ROOT / "content" / "problems" / "token-budget"
RUNNER = ROOT / "tools" / "problem_runner" / "run_suite.py"


class _Runner(Protocol):
    def run_suite(
        self,
        solution_source: str,
        tests_source: str,
        language: str = "python",
        data_sql: str = "",
    ) -> dict[str, Any]: ...


def _load_runner() -> _Runner:
    spec = importlib.util.spec_from_file_location("run_suite", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_runner = _load_runner()


def run(solution: Path, tests: Path) -> dict[str, Any]:
    result = _runner.run_suite(solution.read_text("utf-8"), tests.read_text("utf-8"))
    return result


def run_source(
    solution_source: str, tests: Path, language: str = "python", data_sql: str = ""
) -> dict[str, Any]:
    return _runner.run_suite(solution_source, tests.read_text("utf-8"), language, data_sql)


def run_sql_problem(folder: Path, query_file: str, tests_file: str) -> dict[str, Any]:
    """Run an SQL problem's tests on a query, on the tables in its data.sql."""
    return _runner.run_suite(
        (folder / query_file).read_text("utf-8"),
        (folder / tests_file).read_text("utf-8"),
        "sql",
        (folder / "data.sql").read_text("utf-8"),
    )


def wrong_solutions() -> list[Path]:
    return sorted((PROBLEM / "wrong").glob("*.py"))
