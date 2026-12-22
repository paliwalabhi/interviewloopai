"""The design problem: its numbers, its stages and its rubric."""

from pathlib import Path

from interviewloop.content_format import load_pair

PROBLEM = Path(__file__).parents[2] / "content" / "problems" / "shared-case"

# The facts the interviewer gives when asked.
CASES_PER_MONTH = 2_000_000
STEPS_PER_CASE = 6
INPUT_TOKENS_PER_STEP = 3_000
PEAK_FACTOR = 10
SECONDS_PER_MONTH_RANGE = (28 * 86_400, 31 * 86_400)


def test_the_statement_shown_gives_no_number_away() -> None:
    problem, _ = load_pair(PROBLEM)
    assert not any(c.isdigit() for c in problem.statement), problem.statement


def test_the_facts_hold_the_numbers_the_ranges_come_from() -> None:
    problem, _ = load_pair(PROBLEM)
    facts = " ".join(problem.facts)
    for text in ("2 million", "6 agent steps", "3,000 input tokens", "10 times", "5 seconds"):
        assert text in facts, text


def test_each_reference_range_holds_the_value_computed_from_the_statement() -> None:
    problem, _ = load_pair(PROBLEM)
    ranges = {r.label: r for r in problem.reference_ranges}
    per_case = STEPS_PER_CASE * INPUT_TOKENS_PER_STEP
    expected: dict[str, list[float]] = {
        "average cases per second": [
            CASES_PER_MONTH / seconds for seconds in SECONDS_PER_MONTH_RANGE
        ],
        "peak model calls per second": [CASES_PER_MONTH / 2_592_000 * STEPS_PER_CASE * PEAK_FACTOR],
        "input tokens per case": [per_case],
        "input tokens per month": [CASES_PER_MONTH * per_case],
    }
    assert set(ranges) == set(expected)
    for label, values in expected.items():
        for value in values:
            assert ranges[label].low <= value <= ranges[label].high, (label, value)


def test_stage_minutes_add_up_to_55() -> None:
    problem, _ = load_pair(PROBLEM)
    assert sum(s.minutes for s in problem.stages) == 55
    assert [s.id for s in problem.stages] == [
        "requirements",
        "estimation",
        "interfaces",
        "architecture",
        "deep_dive",
        "evaluation",
        "tradeoffs",
    ]


def test_rubric_has_a_core_signal_in_every_dimension_and_the_expected_size() -> None:
    _, rubric = load_pair(PROBLEM)
    assert len(rubric.dimensions) == 8
    assert len(rubric.signals) == 24
    for dimension in rubric.dimensions:
        assert any(s.dimension == dimension.id and s.weight == "core" for s in rubric.signals)
    assert [c.id for c in rubric.caps] == ["hint3_limits_architecture"]


def test_hints_do_not_repeat_each_other_or_the_statement() -> None:
    problem, _ = load_pair(PROBLEM)
    texts = [h.text for h in problem.hints]
    assert len(set(texts)) == len(texts) == 3
    assert all(t not in problem.statement for t in texts)
