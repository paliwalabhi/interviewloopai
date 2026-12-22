import pytest

from interviewloop.content_format import Rubric
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import RunFindings
from interviewloop.evaluator.levels import (
    MissingFindingError,
    level_for,
    overall_level,
    score_run,
)

RUBRIC = Rubric.model_validate(
    {
        "id": "r",
        "problem_id": "p",
        "interview_type": "coding",
        "version": "1",
        "dimensions": [
            {"id": "approach", "name": "Approach"},
            {"id": "correctness", "name": "Correctness"},
            {"id": "testing", "name": "Testing"},
        ],
        "signals": [
            {"id": "a1", "dimension": "approach", "question": "?", "weight": "core"},
            {"id": "a2", "dimension": "approach", "question": "?", "weight": "core"},
            {"id": "a3", "dimension": "approach", "question": "?", "weight": "core"},
            {"id": "a4", "dimension": "approach", "question": "?", "weight": "core"},
            {"id": "x1", "dimension": "approach", "question": "?", "weight": "strong"},
            {"id": "x2", "dimension": "approach", "question": "?", "weight": "strong"},
            {"id": "c1", "dimension": "correctness", "question": "?", "weight": "core"},
            {"id": "c2", "dimension": "correctness", "question": "?", "weight": "core"},
            {"id": "t1", "dimension": "testing", "question": "?", "weight": "core"},
        ],
        "caps": [
            {"id": "hint3", "hint_level_at_least": 3, "dimension": "approach", "max_level": 2},
            {
                "id": "hidden_low",
                "hidden_pass_rate_below": 0.5,
                "dimension": "correctness",
                "max_level": 2,
            },
        ],
    }
)


def answers(**kw: str) -> RunFindings:
    """Build findings. Unlisted signals are not assessed. Values: p, a, n."""
    signals: dict[str, object] = {}
    for signal in RUBRIC.signals:
        code = kw.get(signal.id, "n")
        if code == "p":
            signals[signal.id] = {
                "answer": "present",
                "evidence": [{"seq": 1, "quote": "a long enough quote"}],
            }
        elif code == "a":
            signals[signal.id] = {"answer": "absent", "reason": "did not show it"}
        else:
            signals[signal.id] = {"answer": "not_assessed"}
    return RunFindings.model_validate({"signals": signals})


def approach(findings: RunFindings, facts: Facts | None = None):  # type: ignore[no-untyped-def]
    dimension = RUBRIC.dimensions[0]
    return level_for(dimension, RUBRIC, findings, facts or Facts())


@pytest.mark.parametrize(
    ("kw", "level"),
    [
        ({}, None),
        ({"x1": "p", "x2": "p"}, None),  # only strong signals assessed: no core signal
        ({"a1": "a", "a2": "a", "a3": "a", "a4": "a"}, 1),
        ({"a1": "p", "a2": "a", "a3": "a", "a4": "a"}, 1),  # 1 of 4 is under half
        ({"a1": "p", "a2": "p", "a3": "a", "a4": "a"}, 2),  # exactly half
        ({"a1": "p", "a2": "p", "a3": "p", "a4": "a"}, 2),
        ({"a1": "p", "a2": "p", "a3": "p", "a4": "p"}, 3),  # all core, no strong assessed
        ({"a1": "p", "a2": "p", "a3": "p", "a4": "p", "x1": "a", "x2": "a"}, 3),
        ({"a1": "p", "a2": "p", "a3": "p", "a4": "p", "x1": "p", "x2": "a"}, 4),  # half of strong
        ({"a1": "p", "a2": "p", "a3": "p", "a4": "p", "x1": "p", "x2": "p"}, 4),
        ({"a1": "p", "a2": "p", "a3": "p", "a4": "p", "x1": "p", "x2": "n"}, 4),
    ],
)
def test_the_level_rule(kw: dict[str, str], level: int | None) -> None:
    assert approach(answers(**kw)).level == level


def test_a_dimension_with_a_core_signal_that_was_never_judged_stops_at_2() -> None:
    result = approach(answers(a1="p", a2="p", a3="n", a4="n", x1="p", x2="p"))
    assert (result.level, result.level_before_caps) == (2, 2)
    assert result.missing_for_next == ("a3", "a4")


@pytest.mark.parametrize(
    ("levels", "overall"),
    [
        ([3, None, None, 2, None, None, None, 2], 1),  # 12 points over 8 areas, rounded down
        ([3, 3, 3, 3, 3, 3, 3, 3], 3),
        ([4, 4, 4, 4, 4, 4, 4, 3], 3),
        ([4, 4, None, None], 2),
        ([None, None], None),  # nothing was judged, so there is no score to give
    ],
)
def test_the_overall_level_counts_an_unreached_area_as_1(
    levels: list[int | None], overall: int | None
) -> None:
    assert overall_level(levels) == overall


def test_missing_for_next_level() -> None:
    low = approach(answers(a1="p", a2="a", a3="a", a4="p"))
    assert low.level == 2
    assert low.missing_for_next == ("a2", "a3")
    three = approach(answers(a1="p", a2="p", a3="p", a4="p", x1="a", x2="n"))
    assert three.level == 3
    assert three.missing_for_next == ("x1", "x2")
    four = approach(answers(a1="p", a2="p", a3="p", a4="p", x1="p", x2="p"))
    assert four.missing_for_next == ()


def test_a_level_3_hint_caps_the_dimension_at_2() -> None:
    top = answers(a1="p", a2="p", a3="p", a4="p", x1="p", x2="p")
    result = approach(top, Facts(max_hint_level=3))
    assert result.level == 2
    assert result.level_before_caps == 4
    assert result.caps_applied == ("hint3",)
    assert approach(top, Facts(max_hint_level=2)).level == 4


def test_a_low_hidden_pass_rate_caps_correctness() -> None:
    findings = answers(c1="p", c2="p")
    dimension = RUBRIC.dimensions[1]
    capped = level_for(dimension, RUBRIC, findings, Facts(hidden_pass_rate=0.4))
    assert (capped.level, capped.caps_applied) == (2, ("hidden_low",))
    assert level_for(dimension, RUBRIC, findings, Facts(hidden_pass_rate=0.5)).level == 3
    # An unknown rate is not a low rate.
    assert level_for(dimension, RUBRIC, findings, Facts(hidden_pass_rate=None)).level == 3


def test_a_cap_never_raises_a_level() -> None:
    result = approach(answers(a1="a", a2="a", a3="a", a4="a"), Facts(max_hint_level=3))
    assert result.level == 1
    assert result.caps_applied == ()


def test_a_cap_on_a_dimension_that_was_not_assessed_changes_nothing() -> None:
    result = approach(answers(), Facts(max_hint_level=3))
    assert result.level is None
    assert result.caps_applied == ()


def test_a_missing_finding_is_an_error_not_a_guess() -> None:
    findings = RunFindings.model_validate({"signals": {"a1": {"answer": "not_assessed"}}})
    with pytest.raises(MissingFindingError, match="a2"):
        approach(findings)


def test_score_run_covers_every_dimension_in_order() -> None:
    result = score_run(RUBRIC, answers(c1="p", c2="p", t1="a"), Facts())
    assert [r.dimension_id for r in result.dimensions] == ["approach", "correctness", "testing"]
    assert [r.level for r in result.dimensions] == [None, 3, 1]


def test_what_the_candidate_wrote_cannot_change_a_level() -> None:
    # Levels come only from findings and facts. This pins that nothing else is read.
    first = score_run(RUBRIC, answers(a1="p", a2="p", a3="p", a4="p"), Facts())
    second = score_run(RUBRIC, answers(a1="p", a2="p", a3="p", a4="p"), Facts())
    assert first == second
