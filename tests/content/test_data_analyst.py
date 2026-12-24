"""The data analyst role: SQL and metrics case rounds, each with a mid-level and a senior rubric.
The SQL problem's reference passes, and each wrong query fails the hidden tests listed for it."""

from pathlib import Path

import pytest
from content_helpers import run_sql_problem

from interviewloop.content_format import Role, find_role, load_problem_rubrics
from interviewloop.content_format.views import candidate_view, interviewer_view, leaked_strings

ROOT = Path(__file__).parents[2]
PROBLEMS = ROOT / "content" / "problems"
SQL = PROBLEMS / "da-store-revenue"
HINT_SIGNAL = "cm_uses_hint_well"

# Each wrong query and the hidden tests it must fail. The first name in each row is the test that
# targets the mistake.
SQL_WRONG_FAILS: dict[str, list[str]] = {
    "ignores_refunds": [
        "test_refunds_are_taken_off",
        "test_a_fully_refunded_month_shows_zero",
        "test_a_refund_counts_in_the_month_of_its_order",
        "test_an_order_with_no_refund_counts_in_full",
        "test_two_refunds_of_one_order_are_both_taken_off_and_the_order_counts_once",
        "test_the_whole_result",
    ],
    "refunds_in_refund_month": [
        "test_a_refund_counts_in_the_month_of_its_order",
        "test_one_row_per_store_and_month_in_order",
        "test_the_whole_result",
    ],
    "join_counts_order_twice": [
        "test_two_refunds_of_one_order_are_both_taken_off_and_the_order_counts_once",
        "test_the_whole_result",
    ],
    "inner_join_drops_orders": [
        "test_an_order_with_no_refund_counts_in_full",
        "test_a_month_after_a_month_with_no_orders_has_no_change",
        "test_change_is_this_month_minus_the_month_before",
        "test_one_row_per_store_and_month_in_order",
        "test_the_whole_result",
    ],
    "lag_ignores_gap": [
        "test_a_month_after_a_month_with_no_orders_has_no_change",
        "test_the_whole_result",
    ],
    "change_reversed": [
        "test_change_is_this_month_minus_the_month_before",
        "test_the_whole_result",
    ],
}


def _role() -> Role:
    return find_role(ROOT / "content" / "roles", "da-store-revenue")


def test_the_role_offers_both_levels_and_its_two_rounds() -> None:
    role = _role()
    assert role.id == "data-analyst" and role.title == "Data Analyst"
    assert role.levels == ("mid", "senior")
    assert [(r.name, r.problem) for r in role.rounds] == [
        ("SQL", "da-store-revenue"),
        ("Metrics case", "da-order-value"),
    ]


def test_each_round_is_the_round_type_the_plan_names() -> None:
    kinds: dict[str, tuple[str, tuple[str, ...]]] = {}
    for round_ in _role().rounds:
        problem, _ = load_problem_rubrics(PROBLEMS / round_.problem)
        kinds[round_.problem] = (problem.interview_type, problem.packages)
    assert kinds == {"da-store-revenue": ("sql", ("duckdb",)), "da-order-value": ("case", ())}


def test_each_problem_has_both_rubrics_with_the_same_dimensions() -> None:
    for round_ in _role().rounds:
        _, rubrics = load_problem_rubrics(PROBLEMS / round_.problem)
        assert sorted(rubrics) == ["mid", "senior"]
        mid, senior = rubrics["mid"], rubrics["senior"]
        assert [d.id for d in mid.dimensions] == [d.id for d in senior.dimensions]
        core = {lvl: sum(s.weight == "core" for s in r.signals) for lvl, r in rubrics.items()}
        assert core["senior"] > core["mid"], round_.problem


def test_a_candidate_with_no_hint_can_still_reach_every_level() -> None:
    """The hint signal is never core, and every dimension has a strong signal other than it,
    because level 4 needs an assessed strong signal (docs/scoring.md)."""
    for round_ in _role().rounds:
        _, rubrics = load_problem_rubrics(PROBLEMS / round_.problem)
        for level, rubric in rubrics.items():
            where = f"{round_.problem} {level}"
            assert all(s.weight != "core" for s in rubric.signals if s.id == HINT_SIGNAL), where
            for dimension in rubric.dimensions:
                strong = [
                    s.id
                    for s in rubric.signals
                    if s.dimension == dimension.id and s.weight == "strong" and s.id != HINT_SIGNAL
                ]
                assert strong, f"{where}: {dimension.id} has no strong signal"


def test_neither_view_leaks_either_rubric() -> None:
    for round_ in _role().rounds:
        problem, rubrics = load_problem_rubrics(PROBLEMS / round_.problem)
        for rubric in rubrics.values():
            assert leaked_strings(candidate_view(problem), problem, rubric) == []
            assert leaked_strings(interviewer_view(problem), problem, rubric) == []


def test_the_sql_reference_passes_and_the_starter_fails() -> None:
    for tests in ("tests_visible.py", "tests_hidden.py"):
        result = run_sql_problem(SQL, "solution.sql", tests)
        assert result["failed"] == 0 and result["error"] is None, result
    assert run_sql_problem(SQL, "solution.sql", "tests_hidden.py")["passed"] == 9
    assert run_sql_problem(SQL, "starter.sql", "tests_visible.py")["failed"] == 2
    assert run_sql_problem(SQL, "starter.sql", "tests_hidden.py")["failed"] == 9


def test_every_wrong_query_is_in_the_table() -> None:
    assert {p.stem for p in (SQL / "wrong").glob("*.sql")} == set(SQL_WRONG_FAILS)


@pytest.mark.parametrize("name", sorted(SQL_WRONG_FAILS))
def test_each_wrong_query_fails_exactly_the_listed_tests(name: str) -> None:
    result = run_sql_problem(SQL, f"wrong/{name}.sql", "tests_hidden.py")
    assert result["error"] is None
    assert sorted(result["failures"]) == sorted(SQL_WRONG_FAILS[name])
