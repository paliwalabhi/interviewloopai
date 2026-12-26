"""The problem runner gives the same totals whatever names the candidate and the tests share."""

from typing import Any

import pytest
from content_helpers import PROBLEM, ROOT, _runner

TESTS = """
def test_doubles():
    assert double(2) == 4

def test_doubles_zero():
    assert double(0) == 0
"""
RIGHT = "def double(n):\n    return 2 * n\n"
WRONG = "def double(n):\n    return n\n"
FREE_POINT = "\ndef test_free_point(): pass\n"


def totals(solution: str) -> dict[str, Any]:
    return _runner.run_suite(solution, TESTS)


@pytest.mark.parametrize("tests_file", ["tests_visible.py", "tests_hidden.py"])
@pytest.mark.parametrize("code_file", ["starter.py", "solution.py"])
def test_a_test_in_the_candidates_code_does_not_change_a_problems_totals(
    code_file: str, tests_file: str
) -> None:
    code = (PROBLEM / code_file).read_text("utf-8")
    tests = (PROBLEM / tests_file).read_text("utf-8")

    without = _runner.run_suite(code, tests)

    assert without["passed"] + without["failed"] > 0
    assert _runner.run_suite(code + FREE_POINT, tests) == without


def test_a_failing_test_in_the_candidates_code_is_not_counted() -> None:
    own_test = "\ndef test_mine():\n    assert False\n"

    assert totals(RIGHT + own_test) == totals(RIGHT)


def test_a_problems_test_counts_when_the_candidate_defines_the_same_name() -> None:
    same_name = "\ndef test_doubles(): pass\n"

    result = totals(WRONG + same_name)

    assert (result["passed"], result["failures"]) == (1, ["test_doubles"])


def test_a_problems_test_runs_when_the_candidates_code_replaces_it_during_the_run() -> None:
    replaces = """
def double(n):
    globals()["test_doubles_zero"] = lambda: None
    return 1
"""

    result = totals(replaces)

    assert (result["passed"], result["failures"]) == (0, ["test_doubles", "test_doubles_zero"])


def test_a_test_in_the_candidates_sql_does_not_change_a_problems_totals() -> None:
    folder = ROOT / "content" / "problems" / "ds-second-week"
    query = (folder / "solution.sql").read_text("utf-8")
    tests = (folder / "tests_hidden.py").read_text("utf-8")
    data = (folder / "data.sql").read_text("utf-8")

    without = _runner.run_suite(query, tests, "sql", data)

    assert without["passed"] > 0 and without["failed"] == 0
    with_test = query + "\n-- def test_free_point(): pass\n"
    assert _runner.run_suite(with_test, tests, "sql", data) == without


@pytest.mark.parametrize("tests_file", ["tests_visible.py", "tests_hidden.py"])
@pytest.mark.parametrize(
    ("helper", "call"),
    [
        pytest.param("def count(items):\n    return len(items)\n", "count(messages)", id="count"),
        pytest.param("def msg(m):\n    return m.text\n", "[msg(m) for m in messages]", id="msg"),
    ],
)
def test_a_correct_solution_may_name_its_helper_like_one_in_the_tests(
    helper: str, call: str, tests_file: str
) -> None:
    solution = (PROBLEM / "solution.py").read_text("utf-8")
    tests = (PROBLEM / tests_file).read_text("utf-8")
    first_line = "    costs = [count_tokens(m.text) for m in messages]\n"
    assert first_line in solution
    with_helper = helper + solution.replace(first_line, f"    {call}\n{first_line}")

    result = _runner.run_suite(with_helper, tests)

    assert result == _runner.run_suite(solution, tests)
    assert result["passed"] > 0 and result["failed"] == 0


def test_a_solution_cannot_call_a_helper_that_only_the_tests_define() -> None:
    tests = "def twice(n):\n    return 2 * n\n" + TESTS

    result = _runner.run_suite("def double(n):\n    return twice(n)\n", tests)

    assert (result["passed"], result["failures"]) == (0, ["test_doubles", "test_doubles_zero"])


@pytest.mark.parametrize("stop", ["raise SystemExit", "import sys\nsys.exit(0)"])
def test_code_that_exits_while_it_loads_did_not_load(stop: str) -> None:
    result = totals(RIGHT + stop + "\n")

    assert (result["passed"], result["failed"], result["failures"]) == (0, 0, [])
    assert result["error"].startswith("SystemExit")


def test_a_function_that_exits_fails_only_the_tests_that_call_it() -> None:
    exits_on_zero = """
def double(n):
    if n == 0:
        raise SystemExit
    return 2 * n
"""

    result = totals(exits_on_zero)

    assert (result["passed"], result["failures"]) == (1, ["test_doubles_zero"])
    assert result["error"] is None
