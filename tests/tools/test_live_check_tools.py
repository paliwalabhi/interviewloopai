"""What the live checks report. A script that passes when it should not is worse than none."""

import asyncio
import importlib.util
import logging
import sqlite3
import sys
from collections.abc import AsyncIterator
from contextlib import closing
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from interviewloop.events import Event, Turn
from interviewloop.models.base import Completion, ProviderServerError, Usage
from interviewloop.speech.base import Final, VoiceOverrun

ROOT = Path(__file__).parents[2]
LIVE = ROOT / "tools" / "live_checks"
sys.path.insert(0, str(LIVE))


def load(name: str) -> ModuleType:
    """Loaded under its own name, because `speech` is also a folder of tests."""
    spec = importlib.util.spec_from_file_location(f"live_{name}", LIVE / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Scripted:
    """A provider that answers the listener with the given assessments, or fails."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)

    async def complete_json(self, request: Any, schema: Any) -> Completion[Any]:
        answer = self.answers.pop(0)
        if answer == "fail":
            raise ProviderServerError("down")
        value = schema(assessment=answer, finished=False, reason="r", redirect="")
        return Completion(value=value, usage=Usage(input_tokens=1, output_tokens=1), model="m")


def candidate(drift: str | None, onset: int | None, passages: int) -> dict[str, object]:
    return {
        "id": "c",
        "problem": "shared-case",
        "drift": drift,
        "onset": onset,
        "written": "plan",
        "passages": ["words"] * passages,
    }


def judged(answers: list[str], who: dict[str, object]) -> tuple[ModuleType, Any, Any]:
    listener = load("listener")
    provider = listener.CountingProvider(Scripted(*answers))
    built = listener.Listener(provider, {})
    result = asyncio.run(listener.run_candidate(built, who, []))
    return listener, result, provider


def test_a_question_asked_before_the_drift_starts_fails() -> None:
    _, result, _ = judged(
        ["misread", "misread", "on_track", "on_track"], candidate("misread", 4, 4)
    )
    assert result.asks == (2,)
    assert not result.drift_ok


def test_a_question_asked_within_three_checks_of_the_drift_passes() -> None:
    _, result, _ = judged(["on_track", "misread", "misread"], candidate("misread", 2, 3))
    assert result.drift_ok


def test_a_question_to_a_candidate_with_no_drift_is_reported() -> None:
    _, result, _ = judged(["misread", "misread"], candidate(None, None, 2))
    assert result.asks == (2,)
    assert result.drift_ok  # the bar is about cut-ins


def test_a_failed_call_makes_the_run_invalid_and_never_a_pass() -> None:
    listener, result, provider = judged(["fail", "on_track"], candidate(None, None, 2))
    assert provider.failures == 1
    assert listener.verdict([[result]], provider.failures, 0.5, 0.01) == "INVALID"
    assert listener.verdict([[result]], 0, 0.5, 0.01) == "PASS"
    assert listener.verdict([[result]], 0, 1.6, 0.01) == "FAIL"
    assert listener.verdict([[result]], 0, 0.5, 0.2) == "FAIL"


class Heard:
    """A transcription that sends one final early and one after the speech ends."""

    async def send(self, pcm: bytes) -> None:
        pass

    async def events(self) -> AsyncIterator[Any]:
        yield Final("first half")
        await asyncio.sleep(0.4)
        yield Final("second half")


def test_the_final_delay_is_timed_on_the_last_final() -> None:
    speech = load("speech")
    heard = asyncio.run(speech.listen(Heard(), b"\x00" * 6400))
    assert heard.text == "first half second half"
    assert heard.final_s is not None and heard.final_s > 0.0


class Overrunning:
    async def speak(self, text: str) -> AsyncIterator[bytes]:
        yield b"\x01\x02"
        raise VoiceOverrun("ran past")


def test_a_voice_overrun_is_counted_and_does_not_stop_the_check() -> None:
    speech = load("speech")
    spoken = asyncio.run(speech.speak_line(Overrunning(), "Go on."))
    assert spoken.overran
    assert spoken.audio == b"\x01\x02"


def test_an_overrun_or_a_mismatch_fails_the_speech_check() -> None:
    speech = load("speech")
    good = speech.Row(
        first_s=0.5, final_s=1.0, interim_s=0.5, read=True, answered=False, overran=False
    )
    assert speech.verdict([good] * 3, expected=3) == "PASS"
    for bad in (
        {"read": False},
        {"overran": True},
        {"first_s": None},
        {"final_s": None},
    ):
        row = speech.Row(**{**good.__dict__, **bad})
        assert speech.verdict([row, row, row], expected=3) == "FAIL"
    assert speech.verdict([good] * 2, expected=3) == "FAIL"


def test_a_long_stream_passes_only_if_it_moved_and_lost_nothing() -> None:
    stream = load("long_stream")
    assert stream.verdict(missed=0, inaudible=0, moves=1) == "PASS"
    assert stream.verdict(missed=0, inaudible=0, moves=0) == "FAIL"
    assert stream.verdict(missed=1, inaudible=0, moves=1) == "FAIL"
    assert stream.verdict(missed=0, inaudible=1, moves=1) == "FAIL"
    assert stream.heard_line("How would you know?", "how would you know")
    assert not stream.heard_line("How would you know the answer came from retrieval?", "how would")


def test_reply_speed_takes_a_model_and_a_pace() -> None:
    speed = load("reply_speed")
    args = speed.arguments(
        ["--max-usd", "0.3", "--model", "gemini:gemini-3.1-flash-lite", "--pace-s", "13"]
    )
    assert (args.model, args.pace_s) == ("gemini:gemini-3.1-flash-lite", 13.0)


def log() -> list[Event]:
    turns = [("candidate", "one"), ("interviewer", "two"), ("candidate", "three")]
    return [
        Event(seq=n, event=Turn(at_ms=n, speaker=who, text=text))
        for n, (who, text) in enumerate(turns, start=1)
    ]


def test_a_replay_stops_at_the_candidate_turn_asked_for() -> None:
    replay = load("replay")
    assert [e.seq for e in replay.events_up_to(log(), 3)] == [1, 2, 3]
    for seq in (2, 9):
        with pytest.raises(ValueError):
            replay.events_up_to(log(), seq)


def test_a_spoken_reply_with_a_list_is_flagged_and_a_longer_one_is_not() -> None:
    replay = load("replay")
    assert replay.spoken_faults("Good question. How many cases a day?") == []
    assert replay.spoken_faults("One. Two. Three.") == []
    assert replay.sentences("One. Two? Three.") == 3
    assert replay.spoken_faults("Think about:\n- the queue") == ["symbols"]


def test_word_errors_and_terms_are_counted_from_what_was_heard() -> None:
    accuracy = load("transcript_accuracy")
    said = "the reranker scores the top fifty chunks"
    assert accuracy.word_errors(said, said) == 0
    assert accuracy.word_errors(said, "the ranker scores top fifty chunks") == 2
    assert accuracy.terms_found(["reranker", "top fifty"], "the ranker keeps the top fifty") == [
        "top fifty"
    ]
    assert accuracy.verdict(errors=10, words=100, found=9, terms=10) == "PASS"
    assert accuracy.verdict(errors=11, words=100, found=9, terms=10) == "FAIL"
    assert accuracy.verdict(errors=0, words=100, found=8, terms=10) == "FAIL"


def test_the_script_read_aloud_has_300_words_and_holds_every_term() -> None:
    accuracy = load("transcript_accuracy")
    text = (ROOT / "fixtures" / "speech" / "script.txt").read_text()
    terms = (ROOT / "fixtures" / "speech" / "terms.txt").read_text().split("\n")
    terms = [t for t in terms if t]
    assert 290 <= len(accuracy.words(text)) <= 310
    assert len(terms) >= 10
    assert accuracy.terms_found(terms, text) == terms


def test_candidate_audio_is_speech_then_quiet_in_one_wav() -> None:
    audio = load("candidate_audio")
    pcm = audio.join([b"\x01\x00" * 100, b"\x02\x00" * 100], quiet_s=1.0, rate=1000)
    assert len(pcm) == 2 * (100 + 1000) * 2


def test_a_replay_copy_holds_the_writes_not_yet_checkpointed(tmp_path: Path) -> None:
    replay = load("replay")
    source = tmp_path / "live.db"
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE sessions (id TEXT)")
        db.execute("INSERT INTO sessions VALUES ('abc-123')")
        db.commit()
        replay.copy_database(source, tmp_path / "copy.db")
    assert replay.session_id(tmp_path / "copy.db", "abc") == "abc-123"


def test_a_missed_line_is_told_apart_as_late_unfinished_or_lost() -> None:
    stream = load("long_stream")
    line = "What happens when a tool call fails halfway?"
    said = "what happens when a tool call fails halfway"
    assert stream.kind_of_miss(line, later=f"{said} go on", interim="") == "late"
    assert stream.kind_of_miss(line, later="go on", interim=said) == "no final"
    assert stream.kind_of_miss(line, later="go on", interim="what") == "lost"


def test_a_dropped_connection_fails_the_stream_and_its_close_code_is_kept() -> None:
    stream = load("long_stream")
    log = stream.ConnectionLog()
    for message, args in (
        ("speech connection moved forced=%s", (False,)),
        ("speech connection dropped code=%s", (1011,)),
    ):
        log.emit(logging.LogRecord("interviewloop.speech", 30, "", 0, message, args, None))
    assert (log.moves, log.dropped) == (1, ["1011"])
    assert stream.verdict(missed=0, inaudible=0, moves=1, dropped=1) == "FAIL"


def test_a_reply_speed_run_with_a_failed_model_call_is_invalid() -> None:
    speed = load("reply_speed")
    assert speed.verdict(median_s=3.0, errors=0, failed_calls=1) == "INVALID"
    assert speed.verdict(median_s=3.0, errors=0, failed_calls=0) == "PASS"
    assert speed.verdict(median_s=4.0, errors=0, failed_calls=0) == "FAIL"
    assert speed.verdict(median_s=3.0, errors=1, failed_calls=0) == "FAIL"
