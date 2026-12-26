from pathlib import Path

import pytest

from interviewloop.content_format import load_pair
from interviewloop.content_format.views import leaked_strings

SHARED_CASE = Path(__file__).parents[2] / "content" / "problems" / "shared-case"


def test_the_leak_check_finds_injected_rubric_text() -> None:
    problem, rubric = load_pair(SHARED_CASE)
    base = problem.statement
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
