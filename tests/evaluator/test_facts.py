import pytest

from interviewloop.content_format import Problem
from interviewloop.evaluator.facts import compute_facts
from interviewloop.events import (
    CodeSnapshot,
    Event,
    Hint,
    IntegritySignal,
    NewEvent,
    PhaseEntered,
    StatedNumber,
    TestRun,
)


def numbered(*events: NewEvent) -> list[Event]:
    return [Event(seq=i, event=e) for i, e in enumerate(events, start=1)]


def problem(ranges: list[dict[str, object]] | None = None) -> Problem:
    return Problem.model_validate(
        {
            "id": "p",
            "title": "P",
            "interview_type": "coding",
            "version": "1",
            "source": "s",
            "licence": "MIT",
            "statement": "x",
            "stages": [{"id": "a", "name": "A", "minutes": 5, "goal": "g"}],
            "reference_ranges": ranges or [],
        }
    )


def run(at: int, suite: str, code_seq: int, passed: int, failed: int) -> TestRun:
    return TestRun.model_validate(
        {
            "at_ms": at,
            "suite": suite,
            "code_seq": code_seq,
            "passed": passed,
            "failed": failed,
            "provenance": "browser",
        }
    )


def test_hidden_pass_rate_comes_from_the_final_snapshot() -> None:
    events = numbered(
        CodeSnapshot(at_ms=1, language="python", code="v1"),
        run(2, "hidden", 1, 2, 8),
        CodeSnapshot(at_ms=3, language="python", code="v2"),
        run(4, "hidden", 3, 9, 1),
        run(5, "visible", 3, 4, 0),
    )
    facts = compute_facts(events, problem())
    assert facts.final_code_seq == 3
    assert facts.hidden_pass_rate == 0.9
    assert facts.visible_pass_rate == 1.0
    assert facts.test_runs == 3


def test_hidden_rate_is_unknown_when_hidden_tests_did_not_run_on_the_final_code() -> None:
    events = numbered(
        CodeSnapshot(at_ms=1, language="python", code="v1"),
        run(2, "hidden", 1, 10, 0),
        CodeSnapshot(at_ms=3, language="python", code="v2"),
    )
    assert compute_facts(events, problem()).hidden_pass_rate is None


def test_the_latest_hidden_run_on_the_final_snapshot_wins() -> None:
    events = numbered(
        CodeSnapshot(at_ms=1, language="python", code="v1"),
        run(2, "hidden", 1, 5, 5),
        run(3, "hidden", 1, 8, 2),
    )
    assert compute_facts(events, problem()).hidden_pass_rate == 0.8


def test_no_code_means_no_rates() -> None:
    facts = compute_facts([], problem())
    assert facts.final_code_seq is None
    assert facts.hidden_pass_rate is None
    assert facts.max_hint_level == 0


def test_hints_stages_and_integrity_signals() -> None:
    events = numbered(
        PhaseEntered(at_ms=1, phase="clarify"),
        Hint(at_ms=2, level=1, text="a"),
        PhaseEntered(at_ms=3, phase="code"),
        Hint(at_ms=4, level=3, text="b"),
        PhaseEntered(at_ms=5, phase="code"),
        IntegritySignal(at_ms=6, signal="paste", chars=400),
        IntegritySignal(at_ms=7, signal="paste", chars=10),
        IntegritySignal(at_ms=8, signal="focus_loss", duration_ms=3000),
    )
    facts = compute_facts(events, problem())
    assert facts.hint_count == 2
    assert facts.max_hint_level == 3
    assert facts.stages_reached == ("clarify", "code")
    assert facts.paste_count == 2
    assert facts.focus_loss_count == 1


def test_stated_numbers_are_compared_with_reference_ranges() -> None:
    ranges = [
        {"label": "Average cases per second", "low": 0.7, "high": 0.9, "unit": "1/s"},
        {"label": "Peak calls per second", "low": 30, "high": 55, "unit": "1/s"},
        {"label": "Tokens per case", "low": 15000, "high": 20000, "unit": "tokens"},
    ]
    events = numbered(
        StatedNumber(at_ms=1, label="average cases per second", value=5, unit="1/s"),
        StatedNumber(at_ms=2, label="Average Cases Per Second", value=0.8, unit="1/s"),
        StatedNumber(at_ms=3, label="peak calls per second", value=500, unit="1/s"),
        StatedNumber(at_ms=4, label="something else", value=1, unit="x"),
    )
    facts = compute_facts(events, problem(ranges))
    by_label = {n.label: n.status for n in facts.numbers}
    assert by_label == {
        "Average cases per second": "in_range",
        "Peak calls per second": "above",
        "Tokens per case": "none",
    }
    low = compute_facts(
        numbered(StatedNumber(at_ms=1, label="tokens per case", value=100, unit="tokens")),
        problem(ranges),
    )
    assert {n.label: n.status for n in low.numbers}["Tokens per case"] == "below"


@pytest.mark.parametrize(("outcome", "rate"), [("ran", 0.75), ("load_error", 0), ("timeout", 0)])
def test_a_hidden_run_that_did_not_finish_counts_as_all_failed(outcome: str, rate: float) -> None:
    hidden = {
        "kind": "test_run",
        "at_ms": 2,
        "suite": "hidden",
        "code_seq": 1,
        "passed": 3,
        "failed": 1,
        "provenance": "browser",
        "outcome": outcome,
    }
    code = {"kind": "code_snapshot", "at_ms": 1, "language": "python", "code": "v1"}
    events = [Event.model_validate({"seq": i, "event": e}) for i, e in enumerate([code, hidden], 1)]
    assert compute_facts(events, problem()).hidden_pass_rate == rate


def test_a_hidden_run_that_counted_no_test_and_names_no_outcome_stays_unknown() -> None:
    """How a load error was saved before runs had an outcome."""
    events = numbered(
        CodeSnapshot(at_ms=1, language="python", code="v1"), run(2, "hidden", 1, 0, 0)
    )
    assert compute_facts(events, problem()).hidden_pass_rate is None
