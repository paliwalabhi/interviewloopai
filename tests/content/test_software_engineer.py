"""The software engineer role: coding and backend design rounds, each with a mid-level and a
senior rubric. The coding problem's reference passes and each wrong solution fails the hidden
tests listed for it; the design problem's reference ranges come from its facts."""

from pathlib import Path

import pytest
from content_helpers import run

from interviewloop.content_format import Role, find_role, load_problem_rubrics
from interviewloop.content_format.views import candidate_view, interviewer_view, leaked_strings

ROOT = Path(__file__).parents[2]
PROBLEMS = ROOT / "content" / "problems"
CODING = PROBLEMS / "se-rate-limit"
DESIGN = PROBLEMS / "se-seat-holds"
HINT_SIGNAL = "cm_uses_hint_well"

# The facts the design interviewer gives when asked.
PEOPLE_WAITING = 300_000
LOADS_EACH = 10
FIRST_MINUTES = 10
SHARE_IN_FIRST_MINUTE = 0.5
SEATS = 20_000
SEATS_PER_ORDER = 2.5

# Each wrong solution and the hidden tests it must fail. The first name in each row is the test
# that targets the mistake.
CODING_WRONG_FAILS: dict[str, list[str]] = {
    "counts_rejected": [
        "test_rejected_requests_do_not_count",
        "test_a_long_run_lets_through_the_right_number",
        "test_the_window_moves_forward",
    ],
    "boundary_off_by_one": [
        "test_a_request_exactly_one_window_later_passes",
        "test_a_long_run_lets_through_the_right_number",
        "test_rejected_requests_do_not_count",
        "test_the_window_moves_forward",
    ],
    "one_limit_for_all": [
        "test_each_client_has_its_own_limit",
        "test_clients_far_apart_do_not_share_a_window",
    ],
    "fixed_windows": ["test_the_window_slides_rather_than_resetting"],
    "changes_the_input": ["test_the_input_is_not_changed"],
}


def _role() -> Role:
    return find_role(ROOT / "content" / "roles", "se-rate-limit")


def test_the_role_offers_both_levels_and_its_two_rounds() -> None:
    role = _role()
    assert role.id == "software-engineer" and role.title == "Software Engineer (backend)"
    assert role.levels == ("mid", "senior")
    assert [(r.name, r.problem) for r in role.rounds] == [
        ("Coding", "se-rate-limit"),
        ("Backend system design", "se-seat-holds"),
    ]


def test_each_round_is_the_round_type_the_plan_names() -> None:
    kinds: dict[str, str] = {}
    for round_ in _role().rounds:
        problem, _ = load_problem_rubrics(PROBLEMS / round_.problem)
        kinds[round_.problem] = problem.interview_type
    assert kinds == {"se-rate-limit": "coding", "se-seat-holds": "design"}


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


def test_the_coding_reference_passes_and_the_starter_fails() -> None:
    for tests in ("tests_visible.py", "tests_hidden.py"):
        result = run(CODING / "solution.py", CODING / tests)
        assert result["failed"] == 0 and result["error"] is None, result
    assert run(CODING / "solution.py", CODING / "tests_hidden.py")["passed"] == 13
    assert run(CODING / "starter.py", CODING / "tests_visible.py")["failed"] == 2
    assert run(CODING / "starter.py", CODING / "tests_hidden.py")["failed"] == 11


def test_every_wrong_coding_solution_is_in_the_table() -> None:
    assert {p.stem for p in (CODING / "wrong").glob("*.py")} == set(CODING_WRONG_FAILS)


@pytest.mark.parametrize("name", sorted(CODING_WRONG_FAILS))
def test_each_wrong_coding_solution_fails_exactly_the_listed_tests(name: str) -> None:
    result = run(CODING / "wrong" / f"{name}.py", CODING / "tests_hidden.py")
    assert result["error"] is None
    assert sorted(result["failures"]) == sorted(CODING_WRONG_FAILS[name])


def test_the_design_statement_gives_no_number_away() -> None:
    problem, _ = load_problem_rubrics(DESIGN)
    assert not any(c.isdigit() for c in problem.statement), problem.statement


def test_the_design_facts_hold_the_numbers_the_ranges_come_from() -> None:
    problem, _ = load_problem_rubrics(DESIGN)
    facts = " ".join(problem.facts)
    for text in ("20,000 seats", "300,000 people", "about 10 times", "first 10 minutes"):
        assert text in facts, text
    for text in ("Half of all seat map loads", "2.5 seats", "about 10 minutes"):
        assert text in facts, text


def test_each_design_range_holds_the_value_computed_from_the_facts() -> None:
    problem, _ = load_problem_rubrics(DESIGN)
    ranges = {r.label: r for r in problem.reference_ranges}
    loads = PEOPLE_WAITING * LOADS_EACH
    expected = {
        "average seat map loads per second": loads / (FIRST_MINUTES * 60),
        "peak seat map loads per second": loads * SHARE_IN_FIRST_MINUTE / 60,
        "orders per second": SEATS / SEATS_PER_ORDER / (FIRST_MINUTES * 60),
    }
    assert set(ranges) == set(expected)
    for label, value in expected.items():
        assert ranges[label].low <= value <= ranges[label].high, (label, value)
    assert (DESIGN / "notes.md").is_file()
