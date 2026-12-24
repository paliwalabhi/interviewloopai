"""Speech to text on Gemini, against messages recorded from the real service."""

import asyncio
import base64
import logging
from collections.abc import AsyncIterator, Callable

import pytest
from pydantic import SecretStr
from speech_fakes import RECORDED, WAIT_AUDIO, WAIT_CLOSED, FakeConnect, FakeSocket

from interviewloop.models.base import Usage
from interviewloop.speech.base import (
    INAUDIBLE,
    Closing,
    Final,
    Interim,
    SpeechEvent,
    SpeechStarted,
    SpeechStopped,
    SpeechUnavailable,
)
from interviewloop.speech.gemini import ENDPOINT, KEY_HEADER, GeminiSpeechToText

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


KEY = "secret-key-123"
LISTEN = RECORDED["listening"]
SILENCE = b"\x00\x00" * 1600  # 100 ms at 16 kHz


def stt(
    connect: FakeConnect,
    usage: list[Usage] | None = None,
    *,
    setup_timeout_s: float = 10.0,
    forced_move_s: float = 40.0,
) -> GeminiSpeechToText:
    on_usage: Callable[[Usage], None] | None = None if usage is None else usage.append
    return GeminiSpeechToText(
        "gemini-transcribe-live-1",
        SecretStr(KEY),
        connect=connect,
        on_usage=on_usage,
        setup_timeout_s=setup_timeout_s,
        forced_move_s=forced_move_s,
    )


async def take(events: AsyncIterator[SpeechEvent], until: type, limit: int = 100) -> list[object]:
    got: list[object] = []
    async with asyncio.timeout(5):
        async for event in events:
            got.append(event)
            if isinstance(event, until) or len(got) >= limit:
                break
    return got


async def test_a_recorded_stream_becomes_speech_events_and_its_usage_is_counted() -> None:
    connect = FakeConnect(FakeSocket(LISTEN["server_messages"]))
    usage: list[Usage] = []
    async with stt(connect, usage).open(["BM25", "reranker"]) as listening:
        got = await take(listening.events(), SpeechStopped)
    final = "After that, a cross-encoder reranker scores the top 50."
    assert got[0] == SpeechStarted()
    assert got[-2:] == [Final(final), SpeechStopped()]
    interims = [e.text for e in got if isinstance(e, Interim)]
    assert interims[0] == "After" and interims[-1] == final
    assert all(a != b for a, b in zip(interims, interims[1:], strict=False))  # no repeats
    assert usage == [Usage(input_tokens=128, output_tokens=16)]


async def test_setup_and_audio_messages_have_the_recorded_shape() -> None:
    socket = FakeSocket([*LISTEN["server_messages"][:1], WAIT_CLOSED])
    async with stt(FakeConnect(socket)).open(["BM25", "reranker"]) as listening:
        await listening.send(SILENCE)
    assert socket.sent[0] == LISTEN["client_setup"]
    assert socket.sent[1] == {
        "realtimeInput": {
            "audio": {
                "data": base64.b64encode(SILENCE).decode(),
                "mimeType": "audio/pcm;rate=16000",
            }
        }
    }


async def test_the_key_goes_in_a_header_and_in_no_url_or_log_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    connect = FakeConnect(FakeSocket(LISTEN["server_messages"]))
    async with stt(connect).open([]) as listening:
        await take(listening.events(), SpeechStopped)
    assert connect.urls == [ENDPOINT]
    assert KEY not in connect.urls[0]
    assert connect.headers[0][KEY_HEADER] == KEY
    assert KEY not in caplog.text


async def test_a_dropped_connection_ends_the_events_as_unavailable() -> None:
    socket = FakeSocket([{"setupComplete": {}}], close_code=1011)
    async with stt(FakeConnect(socket)).open([]) as listening:
        with pytest.raises(SpeechUnavailable):
            await take(listening.events(), Final)


async def test_no_setup_reply_is_unavailable() -> None:
    socket = FakeSocket([WAIT_CLOSED])
    with pytest.raises(SpeechUnavailable):
        async with stt(FakeConnect(socket), setup_timeout_s=0.05).open([]):
            pass


async def test_at_go_away_the_audio_moves_to_a_new_connection_at_the_next_pause() -> None:
    first = FakeSocket(
        [
            {"setupComplete": {}},
            {"voiceActivity": {"type": "ACTIVITY_START"}},
            {"serverContent": {"interimInputTranscription": {"text": "First part"}}},
            {"goAway": {"timeLeft": "50s"}},
            {"voiceActivity": {"type": "ACTIVITY_END"}},
            {"serverContent": {"inputTranscription": {"text": "First part."}}},
            WAIT_CLOSED,
        ]
    )
    second = FakeSocket(
        [
            {"setupComplete": {}},
            {WAIT_AUDIO: 1},
            {"voiceActivity": {"type": "ACTIVITY_START"}},
            {"serverContent": {"inputTranscription": {"text": "Second part."}}},
            WAIT_CLOSED,
        ]
    )
    connect = FakeConnect(first, second)
    async with stt(connect).open([]) as listening:
        events = listening.events()
        got = await take(events, SpeechStopped)
        assert Closing(ms_left=50_000) in got
        sent_before = len(first.audio)
        await listening.send(SILENCE)
        got += await take(events, Final)
        got += await take(events, Final)
    assert Final("First part.") in got and Final("Second part.") in got
    assert INAUDIBLE not in [e.text for e in got if isinstance(e, Final)]
    assert len(second.audio) == 1 and len(first.audio) == sent_before
    assert second.sent[0]["setup"] == first.sent[0]["setup"]
    assert first.closed


async def test_with_no_pause_the_move_is_forced_and_marked_inaudible() -> None:
    first = FakeSocket(
        [
            {"setupComplete": {}},
            {"voiceActivity": {"type": "ACTIVITY_START"}},
            {"goAway": {"timeLeft": "50s"}},
            WAIT_CLOSED,
        ]
    )
    second = FakeSocket([{"setupComplete": {}}, WAIT_CLOSED])
    async with stt(FakeConnect(first, second), forced_move_s=0.05).open([]) as listening:
        events = listening.events()

        async def talk() -> None:
            for _ in range(40):
                await listening.send(SILENCE)
                await asyncio.sleep(0.01)

        talking = asyncio.create_task(talk())
        got = await take(events, Final)
        await talking
    assert got[-1] == Final(INAUDIBLE)
    assert second.audio  # the rest of the audio went to the new connection


async def test_closing_while_the_next_connection_is_still_opening_closes_both() -> None:
    first = FakeSocket([{"setupComplete": {}}, {"goAway": {"timeLeft": "50s"}}, WAIT_CLOSED])
    second = FakeSocket([WAIT_CLOSED])  # its setup never completes
    connect = FakeConnect(first, second)
    # Shorter than the setup timeout and the forced move, so neither can end the hand-over.
    async with asyncio.timeout(2):
        async with stt(connect).open([]) as listening:
            await take(listening.events(), Closing)
            while not second.sent:
                await asyncio.sleep(0)
    assert first.closed and second.closed
