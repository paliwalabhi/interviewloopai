from interviewloop.evaluator.findings import RunFindings
from interviewloop.evaluator.quotes import check_quotes, event_text
from interviewloop.events import (
    CodeSnapshot,
    Diagram,
    Event,
    Hint,
    NewEvent,
    Turn,
)


def numbered(*events: NewEvent) -> list[Event]:
    return [Event(seq=i, event=e) for i, e in enumerate(events, start=1)]


EVENTS = numbered(
    Turn(at_ms=1, speaker="interviewer", text="What happens when the budget is zero?"),
    Turn(at_ms=2, speaker="candidate", text="I would return an empty list\nwhen nothing fits."),
    CodeSnapshot(at_ms=3, language="python", code="def fit(messages):\n    return []\n"),
    Diagram(
        at_ms=4,
        scene={"elements": [{"type": "text", "text": "Case log with version number"}]},
    ),
    Hint(at_ms=5, level=1, text="Think about the empty list."),
)


def findings(seq: int, quote: str) -> RunFindings:
    return RunFindings.model_validate(
        {"signals": {"s1": {"answer": "present", "evidence": [{"seq": seq, "quote": quote}]}}}
    )


def kinds(seq: int, quote: str) -> list[str]:
    return [e.kind for e in check_quotes(findings(seq, quote), EVENTS)]


def test_a_real_candidate_quote_passes() -> None:
    assert kinds(2, "I would return an empty list") == []


def test_whitespace_differences_are_ignored() -> None:
    assert kinds(2, "empty   list when\n nothing fits") == []
    assert kinds(3, "def fit(messages): return []") == []


def test_a_quote_in_a_diagram_label_passes() -> None:
    assert kinds(4, "Case log with version") == []


def test_a_made_up_quote_is_rejected() -> None:
    assert kinds(2, "I would use a priority queue here") == ["not_found"]


def test_a_wrong_event_number_is_rejected() -> None:
    assert kinds(99, "I would return an empty list") == ["unknown_event"]
    assert kinds(3, "I would return an empty list") == ["not_found"]


def test_the_interviewers_words_are_rejected() -> None:
    assert kinds(1, "What happens when the budget") == ["not_candidate"]
    assert kinds(5, "Think about the empty list") == ["not_candidate"]


def test_a_short_quote_is_rejected() -> None:
    assert kinds(2, "empty") == ["too_short"]
    assert kinds(2, "   empty    ") == ["too_short"]


def test_matching_is_case_sensitive() -> None:
    assert kinds(2, "I WOULD RETURN AN EMPTY LIST") == ["not_found"]


def test_a_quote_cannot_span_two_events() -> None:
    assert kinds(2, "when nothing fits. def fit(messages)") == ["not_found"]


def test_unscored_strengths_are_checked_too() -> None:
    f = RunFindings.model_validate(
        {
            "signals": {},
            "unscored_strengths": [
                {"text": "Nice", "evidence": [{"seq": 2, "quote": "never said this sentence"}]}
            ],
        }
    )
    errors = check_quotes(f, EVENTS)
    assert [e.kind for e in errors] == ["not_found"]
    assert errors[0].where == "unscored_strengths.0"


def test_errors_say_which_signal_failed() -> None:
    errors = check_quotes(findings(2, "never said this sentence"), EVENTS)
    assert errors[0].where == "signals.s1"
    assert errors[0].seq == 2


def test_event_text_covers_only_candidate_material() -> None:
    assert event_text(EVENTS[0].event) is None
    assert event_text(EVENTS[4].event) is None
    assert event_text(EVENTS[3].event) == "Case log with version number"


def test_a_quote_must_match_the_corrected_words() -> None:
    events = numbered(
        Turn(at_ms=1, speaker="candidate", text="I would add a reran car stage", source="speech"),
        Turn(at_ms=2, speaker="candidate", text="I would add a reranker stage", corrects=1),
    )
    assert check_quotes(findings(1, "I would add a reranker stage"), events) == []
    assert [e.kind for e in check_quotes(findings(1, "I would add a reran car stage"), events)] == [
        "not_found"
    ]
    # The correction is not an event a quote can name: it belongs to the turn it fixes.
    assert [e.kind for e in check_quotes(findings(2, "I would add a reranker stage"), events)] == [
        "unknown_event"
    ]
