from pathlib import Path

import pytest

from interviewloop.content_format import load_pair
from interviewloop.content_format.views import (
    candidate_view,
    interviewer_view,
    leaked_strings,
    main,
)

SAMPLE = Path(__file__).parent / "sample"
SHARED_CASE = Path(__file__).parents[2] / "content" / "problems" / "shared-case"


def test_candidate_view_has_title_statement_and_stage_names_only() -> None:
    problem, _ = load_pair(SAMPLE)
    view = candidate_view(problem)
    assert "Sample coding problem" in view
    assert "Write a function that returns the sum of a list." in view
    assert "1. Clarify" in view and "2. Code" in view
    assert "Agree on inputs" not in view  # a stage goal
    assert "Think about the empty list" not in view  # a hint


def test_interviewer_view_adds_goals_and_hints() -> None:
    problem, _ = load_pair(SAMPLE)
    view = interviewer_view(problem)
    assert "Clarify (5 min): Agree on inputs and edge cases" in view
    assert "Level 1: Think about the empty list." in view
    assert "Level 2: A loop with one running total is enough." in view


def test_neither_view_of_the_sample_leaks() -> None:
    problem, rubric = load_pair(SAMPLE)
    for view in (candidate_view(problem), interviewer_view(problem)):
        assert leaked_strings(view, problem, rubric) == []


def test_neither_view_of_the_real_design_problem_leaks() -> None:
    problem, rubric = load_pair(SHARED_CASE)
    for view in (candidate_view(problem), interviewer_view(problem)):
        assert leaked_strings(view, problem, rubric) == []


def test_the_leak_check_finds_injected_rubric_text() -> None:
    problem, rubric = load_pair(SHARED_CASE)
    base = candidate_view(problem)
    signal = rubric.signals[0]
    assert leaked_strings(base + signal.id, problem, rubric) == [signal.id]
    assert signal.question in leaked_strings(base + signal.question.upper(), problem, rubric)
    cap = rubric.caps[0]
    assert cap.id in leaked_strings(base + cap.id, problem, rubric)
    label = problem.reference_ranges[0].label
    assert label in leaked_strings(base + f" {label.title()}", problem, rubric)


@pytest.mark.parametrize(
    "injected", ["0.7", "55", "15,000", "20000", "30 billion", "40,000,000,000"]
)
def test_the_leak_check_finds_range_numbers(injected: str) -> None:
    problem, rubric = load_pair(SHARED_CASE)
    assert leaked_strings(f"about {injected} here", problem, rubric) != []


def test_the_leak_check_ignores_numbers_inside_other_numbers() -> None:
    problem, rubric = load_pair(SHARED_CASE)
    assert leaked_strings("3,000 tokens, 400 back, 2,550 and 3.55 and 155", problem, rubric) == []


def test_command_prints_both_views_and_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(SHARED_CASE)]) == 0
    out = capsys.readouterr().out
    assert "=== candidate view ===" in out and "=== interviewer view ===" in out
    assert "leaks in candidate view: none" in out
    assert "leaks in interviewer view: none" in out


def test_command_usage_and_bad_folder(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert main([]) == 2
    assert main([str(tmp_path)]) == 1
    assert "problem.toml" in capsys.readouterr().out
