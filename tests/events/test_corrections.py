"""A spoken turn can be corrected. Every reader sees the newest words, and both stay in the log."""

import time

from interviewloop.events import Event, NewEvent, PhaseEntered, Probe, Turn, apply_corrections


def numbered(*events: NewEvent) -> list[Event]:
    return [Event(seq=i, event=e) for i, e in enumerate(events, start=1)]


def said(text: str, at: int = 1) -> Turn:
    return Turn(at_ms=at, speaker="candidate", text=text, source="speech")


def test_a_corrected_turn_reads_with_the_new_words_and_the_correction_is_not_a_turn() -> None:
    events = numbered(
        PhaseEntered(at_ms=0, phase="requirements", reason="start"),
        said("I would use a BM 25 index"),
        Turn(at_ms=2, speaker="candidate", text="I would use a BM25 index", corrects=2),
    )
    view = apply_corrections(events)
    assert [e.seq for e in view] == [1, 2]
    turn = view[1].event
    assert isinstance(turn, Turn)
    assert turn.text == "I would use a BM25 index"
    assert turn.source == "speech" and turn.corrects is None
    assert events[1].event.text == "I would use a BM 25 index"  # type: ignore[union-attr]


def test_the_newest_correction_wins() -> None:
    events = numbered(
        said("first"),
        Turn(at_ms=2, speaker="candidate", text="second", corrects=1),
        Turn(at_ms=3, speaker="candidate", text="third", corrects=1),
    )
    assert [e.event.text for e in apply_corrections(events)] == ["third"]  # type: ignore[union-attr]


def test_a_log_with_no_corrections_reads_as_it_is_and_applying_twice_changes_nothing() -> None:
    events = numbered(said("plain"), Probe(at_ms=2, topic="redirect", text="How does it scale?"))
    assert apply_corrections(events) == events
    corrected = apply_corrections(
        [*events, Event(seq=3, event=Turn(at_ms=3, speaker="candidate", text="clear", corrects=1))]
    )
    assert apply_corrections(corrected) == corrected


def test_a_correction_of_anything_but_a_candidate_turn_changes_nothing() -> None:
    events = numbered(
        Turn(at_ms=1, speaker="interviewer", text="What is the peak load?"),
        Turn(at_ms=2, speaker="candidate", text="rewritten", corrects=1),
    )
    view = apply_corrections(events)
    assert [e.seq for e in view] == [1]
    assert view[0].event.text == "What is the peak load?"  # type: ignore[union-attr]


def test_corrections_on_1000_events_apply_in_under_50_ms() -> None:
    body: list[NewEvent] = []
    for i in range(500):
        body.append(said(f"turn {i}", at=i * 2))
        body.append(
            Turn(at_ms=i * 2 + 1, speaker="candidate", text=f"turn {i}!", corrects=i * 2 + 1)
        )
    events = numbered(*body)
    # The best of five runs, so a busy CI machine pausing the test once does not fail it.
    timings = []
    for _ in range(5):
        started = time.perf_counter()
        view = apply_corrections(events)
        timings.append(time.perf_counter() - started)
    assert min(timings) < 0.05
    assert len(view) == 500
