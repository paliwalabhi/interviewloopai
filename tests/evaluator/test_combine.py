import pytest

from interviewloop.evaluator.combine import combine, combine_levels
from interviewloop.evaluator.levels import DimensionResult, RunResult


@pytest.mark.parametrize(
    ("levels", "level", "confidence"),
    [
        ((3, 3, 3), 3, "high"),
        ((2, 3, 3), 3, "low"),
        ((3, 2, 3), 3, "low"),
        ((1, 2, 4), 2, "low"),
        ((4, 1, 2), 2, "low"),
        ((None, 3, 2), 2, "low"),  # one not assessed: the lower of the other two
        ((3, None, 3), 3, "low"),
        ((None, None, 3), None, "low"),  # two or more not assessed
        ((None, None, None), None, "high"),
    ],
)
def test_the_middle_level_wins(
    levels: tuple[int | None, int | None, int | None], level: int | None, confidence: str
) -> None:
    assert combine_levels(levels) == (level, confidence)


def test_exactly_three_runs_are_needed() -> None:
    with pytest.raises(ValueError, match="three"):
        combine_levels((3, 3))
    with pytest.raises(ValueError, match="three"):
        combine([])


def result(
    level: int | None, missing: tuple[str, ...] = (), caps: tuple[str, ...] = ()
) -> RunResult:
    return RunResult(
        dimensions=(
            DimensionResult(
                dimension_id="d",
                level=level,
                level_before_caps=level,
                caps_applied=caps,
                missing_for_next=missing,
            ),
        )
    )


def test_combine_reports_each_runs_level_and_the_chosen_runs_gaps() -> None:
    outcomes = combine([result(2, ("a",)), result(3, ("b",), ("hint3",)), result(3, ("c",))])
    assert len(outcomes) == 1
    outcome = outcomes[0]
    assert outcome.dimension_id == "d"
    assert outcome.level == 3
    assert outcome.confidence == "low"
    assert outcome.run_levels == (2, 3, 3)
    assert outcome.missing_for_next == ("b",)  # first run that matches the chosen level
    assert outcome.caps_applied == ("hint3",)


def test_runs_must_cover_the_same_dimensions() -> None:
    other = RunResult(
        dimensions=(
            DimensionResult(
                dimension_id="e",
                level=1,
                level_before_caps=1,
                caps_applied=(),
                missing_for_next=(),
            ),
        )
    )
    with pytest.raises(ValueError, match="dimensions"):
        combine([result(1), result(1), other])
