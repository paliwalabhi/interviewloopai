"""The data scientist role: SQL, experiment and pandas coding rounds, each with a mid-level and a
senior rubric. The SQL and coding problems' references pass, and each wrong solution fails the
hidden tests listed for it."""

from pathlib import Path

import pytest
from content_helpers import run, run_sql_problem

from interviewloop.content_format import Role, find_role, load_problem_rubrics
from interviewloop.content_format.views import candidate_view, interviewer_view, leaked_strings

ROOT = Path(__file__).parents[2]
PROBLEMS = ROOT / "content" / "problems"
SQL = PROBLEMS / "ds-second-week"
CODING = PROBLEMS / "ds-test-conversion"

# Each wrong query and the hidden tests it must fail. The first name in each row is the test that
# targets the mistake.
SQL_WRONG_FAILS: dict[str, list[str]] = {
    "inner_join_drops_users": [
        "test_a_user_with_no_lessons_counts_as_signed_up",
        "test_the_whole_result",
    ],
    "counts_lessons_not_users": [
        "test_a_user_with_several_second_week_lessons_counts_once",
        "test_the_whole_result",
    ],
    "day_14_counts": ["test_day_14_is_not_the_second_week", "test_the_whole_result"],
    "next_calendar_week": [
        "test_day_5_is_not_the_second_week",
        "test_a_sunday_signup_belongs_to_the_week_that_began_on_monday",
        "test_the_whole_result",
    ],
    "integer_division": [
        "test_return_rate_is_a_fraction_rounded_to_two_places",
        "test_the_whole_result",
    ],
    # A week that starts on Sunday moves every week's date, so every test fails.
    "weeks_start_on_sunday": [
        "test_a_sunday_signup_belongs_to_the_week_that_began_on_monday",
        "test_a_user_with_no_lessons_counts_as_signed_up",
        "test_a_user_with_several_second_week_lessons_counts_once",
        "test_a_week_with_no_returns_shows_zero",
        "test_day_14_is_not_the_second_week",
        "test_day_5_is_not_the_second_week",
        "test_day_7_and_day_13_are_the_second_week",
        "test_lessons_from_unknown_users_are_ignored",
        "test_one_row_per_signup_week_oldest_first",
        "test_return_rate_is_a_fraction_rounded_to_two_places",
        "test_the_whole_result",
    ],
}

CODING_WRONG_FAILS: dict[str, list[str]] = {
    "keeps_users_in_both_variants": [
        "test_a_user_in_both_variants_is_left_out",
    ],
    "counts_orders_before_assignment": [
        "test_an_order_before_the_assignment_does_not_count",
    ],
    "counts_orders_not_users": [
        "test_several_orders_count_as_one_conversion",
    ],
    "counts_repeat_assignments": [
        "test_a_repeat_assignment_counts_once",
        "test_the_first_assignment_starts_the_window",
    ],
    "starts_at_the_last_assignment": [
        "test_the_first_assignment_starts_the_window",
    ],
    "changes_the_input": [
        "test_the_inputs_are_not_changed",
    ],
}


def _role() -> Role:
    return find_role(ROOT / "content" / "roles", "ds-second-week")


def test_the_role_offers_both_levels_and_its_three_rounds() -> None:
    role = _role()
    assert role.id == "data-scientist" and role.title == "Data Scientist"
    assert role.levels == ("mid", "senior")
    assert [(r.name, r.problem) for r in role.rounds] == [
        ("SQL", "ds-second-week"),
        ("Experiment", "ds-checkout-test"),
        ("Coding", "ds-test-conversion"),
    ]


def test_each_round_is_the_round_type_the_plan_names() -> None:
    kinds: dict[str, tuple[str, tuple[str, ...]]] = {}
    for round_ in _role().rounds:
        problem, _ = load_problem_rubrics(PROBLEMS / round_.problem)
        kinds[round_.problem] = (problem.interview_type, problem.packages)
    assert kinds == {
        "ds-second-week": ("sql", ("duckdb",)),
        "ds-checkout-test": ("case", ()),
        "ds-test-conversion": ("coding", ("pandas",)),
    }


def test_each_problem_has_both_rubrics_with_the_same_dimensions() -> None:
    for round_ in _role().rounds:
        _, rubrics = load_problem_rubrics(PROBLEMS / round_.problem)
        assert sorted(rubrics) == ["mid", "senior"]
        mid, senior = rubrics["mid"], rubrics["senior"]
        assert [d.id for d in mid.dimensions] == [d.id for d in senior.dimensions]
        core = {lvl: sum(s.weight == "core" for s in r.signals) for lvl, r in rubrics.items()}
        assert core["senior"] > core["mid"], round_.problem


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
    assert run_sql_problem(SQL, "solution.sql", "tests_hidden.py")["passed"] == 11
    assert run_sql_problem(SQL, "starter.sql", "tests_visible.py")["failed"] == 2
    assert run_sql_problem(SQL, "starter.sql", "tests_hidden.py")["failed"] == 11


def test_every_wrong_query_is_in_the_table() -> None:
    assert {p.stem for p in (SQL / "wrong").glob("*.sql")} == set(SQL_WRONG_FAILS)


@pytest.mark.parametrize("name", sorted(SQL_WRONG_FAILS))
def test_each_wrong_query_fails_exactly_the_listed_tests(name: str) -> None:
    result = run_sql_problem(SQL, f"wrong/{name}.sql", "tests_hidden.py")
    assert result["error"] is None
    assert sorted(result["failures"]) == sorted(SQL_WRONG_FAILS[name])


def test_the_coding_reference_passes_and_the_starter_fails() -> None:
    for tests in ("tests_visible.py", "tests_hidden.py"):
        result = run(CODING / "solution.py", CODING / tests)
        assert result["failed"] == 0 and result["error"] is None, result
    assert run(CODING / "solution.py", CODING / "tests_hidden.py")["passed"] == 12
    assert run(CODING / "starter.py", CODING / "tests_visible.py")["failed"] == 3
    assert run(CODING / "starter.py", CODING / "tests_hidden.py")["failed"] >= 10


def test_every_wrong_coding_solution_is_in_the_table() -> None:
    assert {p.stem for p in (CODING / "wrong").glob("*.py")} == set(CODING_WRONG_FAILS)


@pytest.mark.parametrize("name", sorted(CODING_WRONG_FAILS))
def test_each_wrong_coding_solution_fails_exactly_the_listed_tests(name: str) -> None:
    result = run(CODING / "wrong" / f"{name}.py", CODING / "tests_hidden.py")
    assert result["error"] is None
    assert sorted(result["failures"]) == sorted(CODING_WRONG_FAILS[name])


HINT_SIGNAL = "cm_uses_hint_well"


def test_a_candidate_with_no_hint_can_still_reach_every_level() -> None:
    """The hint signal is not assessed when no hint was given, so it is never core, or a strong
    candidate would stop at level 2. Level 4 needs a strong signal that was assessed, so every
    dimension has a strong signal other than the hint signal."""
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
