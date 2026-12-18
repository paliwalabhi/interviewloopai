"""The token-budget problem: the reference passes, and each wrong solution fails on purpose."""

import pytest
from content_helpers import PROBLEM, _runner, run, wrong_solutions

from interviewloop.content_format import load_pair

HIDDEN = PROBLEM / "tests_hidden.py"
VISIBLE = PROBLEM / "tests_visible.py"

# Each wrong solution and the hidden tests it must fail. A reviewer reads this table to see what
# each wrong solution is for. The first name in each row is the test that targets the mistake.
WRONG_FAILS: dict[str, list[str]] = {
    "drops_newest_first": [
        "test_one_token_over_drops_the_oldest",
        "test_drops_oldest_until_it_fits",
        "test_tool_pair_is_kept_together",
        "test_tool_pair_is_dropped_together",
    ],
    "off_by_one_budget": [
        "test_total_exactly_equal_to_budget_fits",
        "test_drops_oldest_until_it_fits",
        "test_tool_pair_is_kept_together",
        "test_original_order_is_kept",
        "test_duplicate_messages_are_told_apart_by_position",
    ],
    "splits_tool_pair": ["test_tool_pair_is_dropped_together"],
    "reorders_messages": ["test_original_order_is_kept"],
    "ignores_pinned": [
        "test_pinned_message_in_the_middle_is_kept",
        "test_a_pinned_call_keeps_its_result",
        "test_required_messages_over_the_budget_raise",
    ],
    "mutates_input": [
        "test_drops_oldest_until_it_fits",
        "test_pinned_message_in_the_middle_is_kept",
        "test_last_user_message_is_kept",
        "test_tool_pair_is_kept_together",
        "test_tool_pair_is_dropped_together",
        "test_a_pinned_call_keeps_its_result",
        "test_input_list_is_not_changed",
        "test_duplicate_messages_are_told_apart_by_position",
        "test_count_tokens_is_called_at_most_twice_per_message",
    ],
    "no_error_on_overflow": [
        "test_required_messages_over_the_budget_raise",
        "test_budget_zero",
    ],
    "recounts_every_loop": ["test_count_tokens_is_called_at_most_twice_per_message"],
}


def test_the_reference_passes_every_test() -> None:
    for tests in (VISIBLE, HIDDEN):
        result = run(PROBLEM / "solution.py", tests)
        assert result["failed"] == 0 and result["error"] is None, result
        assert result["passed"] >= 4


def test_every_wrong_solution_is_in_the_table_and_the_table_has_no_extras() -> None:
    assert {p.stem for p in wrong_solutions()} == set(WRONG_FAILS)


@pytest.mark.parametrize("name", sorted(WRONG_FAILS))
def test_each_wrong_solution_fails_exactly_the_listed_tests(name: str) -> None:
    result = run(PROBLEM / "wrong" / f"{name}.py", HIDDEN)
    assert result["error"] is None
    assert sorted(result["failures"]) == sorted(WRONG_FAILS[name])


def test_the_starter_loads_and_fails_the_hidden_tests() -> None:
    result = run(PROBLEM / "starter.py", HIDDEN)
    assert result["error"] is None
    assert result["failed"] >= 10
    assert run(PROBLEM / "starter.py", VISIBLE)["failed"] >= 3


def test_visible_tests_are_a_small_subset_with_their_own_names() -> None:
    visible = run(PROBLEM / "solution.py", VISIBLE)["passed"]
    hidden = run(PROBLEM / "solution.py", HIDDEN)["passed"]
    assert visible == 4
    assert hidden >= 14


def test_problem_and_rubric_load() -> None:
    problem, rubric = load_pair(PROBLEM)
    assert problem.interview_type == "coding"
    assert sum(s.minutes for s in problem.stages) == 45
    assert len(rubric.dimensions) == 6
    assert len(rubric.signals) == 20
    assert {c.id for c in rubric.caps} == {
        "hint3_limits_problem_solving",
        "low_hidden_pass_rate_limits_correctness",
    }


def test_the_statement_gives_no_hint_text_or_rubric() -> None:
    problem, _ = load_pair(PROBLEM)
    for hint in problem.hints:
        assert hint.text not in problem.statement
    assert "signal" not in problem.statement.lower()


def test_a_solution_that_will_not_load_reports_an_error() -> None:
    result = _runner.run_suite("def broken(:\n", "def test_x():\n    pass\n")
    assert result["error"] is not None and result["error"].startswith("SyntaxError")
    assert result["passed"] == 0
