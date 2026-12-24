"""The product manager role: three rounds, each with a mid-level and a senior rubric."""

from pathlib import Path

from interviewloop.content_format import find_role, load_problem_rubrics
from interviewloop.content_format.views import candidate_view, interviewer_view, leaked_strings

ROOT = Path(__file__).parents[2]
ROLE = find_role(ROOT / "content" / "roles", "pm-lapsed-members")


def test_the_role_offers_both_levels_and_its_three_rounds() -> None:
    assert ROLE.id == "product-manager" and ROLE.levels == ("mid", "senior")
    assert [r.problem for r in ROLE.rounds] == [
        "pm-lapsed-members",
        "pm-sharing-drop",
        "pm-saying-no",
    ]


def test_each_problem_has_both_rubrics_with_the_same_dimensions() -> None:
    for round_ in ROLE.rounds:
        _, rubrics = load_problem_rubrics(ROOT / "content" / "problems" / round_.problem)
        assert sorted(rubrics) == ["mid", "senior"]
        mid, senior = rubrics["mid"], rubrics["senior"]
        assert [d.id for d in mid.dimensions] == [d.id for d in senior.dimensions]
        core = {lvl: sum(s.weight == "core" for s in r.signals) for lvl, r in rubrics.items()}
        assert core["senior"] > core["mid"], round_.problem


def test_neither_view_leaks_either_rubric() -> None:
    for round_ in ROLE.rounds:
        problem, rubrics = load_problem_rubrics(ROOT / "content" / "problems" / round_.problem)
        for rubric in rubrics.values():
            assert leaked_strings(candidate_view(problem), problem, rubric) == []
            assert leaked_strings(interviewer_view(problem), problem, rubric) == []


def test_every_dimension_can_reach_level_4() -> None:
    """Level 4 needs an assessed strong signal, so a dimension with none stops at level 3."""
    for round_ in ROLE.rounds:
        _, rubrics = load_problem_rubrics(ROOT / "content" / "problems" / round_.problem)
        for level, rubric in rubrics.items():
            for dimension in rubric.dimensions:
                weights = [s.weight for s in rubric.signals if s.dimension == dimension.id]
                assert "strong" in weights, f"{round_.problem} {level}: {dimension.id}"
