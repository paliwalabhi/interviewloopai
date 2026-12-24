"""The voice on Gemini: each line read word for word, and stopped if it runs too long."""

import asyncio
import base64
import logging

import pytest
from pydantic import SecretStr
from speech_fakes import RECORDED, SLEEP, WAIT_CLOSED, FakeConnect, FakeSocket, unstub

from interviewloop.models.base import Usage
from interviewloop.speech.base import SPEAK_BYTES_PER_SECOND, SpeechUnavailable, VoiceOverrun
from interviewloop.speech.gemini import KEY_HEADER, GeminiVoice, overrun_limit_s, speak_frame

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


KEY = "secret-key-456"
SPEAK = RECORDED["speaking"]
LINE = "Let me stop you there for a second."


def voice(connect: FakeConnect, usage: list[Usage] | None = None) -> GeminiVoice:
    return GeminiVoice(
        "gemini-3.8-live",
        SecretStr(KEY),
        connect=connect,
        on_usage=None if usage is None else usage.append,
    )


def audio(seconds: float) -> dict[str, object]:
    data = base64.b64encode(b"\x00" * int(seconds * SPEAK_BYTES_PER_SECOND)).decode()
    return {
        "serverContent": {
            "modelTurn": {
                "parts": [{"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": data}}]
            }
        }
    }


async def test_a_recorded_line_is_framed_read_and_ends_at_turn_complete() -> None:
    socket = FakeSocket(unstub(SPEAK["server_messages"]))
    usage: list[Usage] = []
    speaker = voice(FakeConnect(socket), usage)
    chunks = [c async for c in speaker.speak(LINE)]
    await speaker.aclose()
    assert socket.sent[0] == SPEAK["client_setup"]
    assert socket.sent[1] == SPEAK["client_line"]
    stubbed = 12800 + 10240 + 23040 + 15360 + 20480 + 17920 + 10240 + 25600 + 20480 + 7680
    assert sum(len(c) for c in chunks) == 2 + stubbed * 3 // 4
    assert usage == [Usage(input_tokens=1133, output_tokens=211 + 57)]


def test_double_quotes_in_a_line_become_single_quotes() -> None:
    assert speak_frame('Say "hello" first.') == (
        "Read aloud, word for word, only the words between the quotes: \"Say 'hello' first.\""
    )
    assert speak_frame(LINE) == SPEAK["client_line"]["realtimeInput"]["text"]


def test_the_overrun_limit_follows_the_length_of_the_line() -> None:
    assert overrun_limit_s("x" * 140) == pytest.approx(140 / 14 * 1.3 + 1)


async def test_audio_past_the_limit_is_stopped_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    line = "Yes."  # 4 / 14 * 1.3 + 1, about 1.37 s
    first = FakeSocket(
        [
            {"setupComplete": {}},
            audio(1.0),
            audio(1.0),
            audio(1.0),
            {"serverContent": {"turnComplete": True}},
        ]
    )
    second = FakeSocket(
        [{"setupComplete": {}}, audio(0.2), {"serverContent": {"turnComplete": True}}]
    )
    connect = FakeConnect(first, second)
    speaker = voice(connect)
    played = bytearray()
    with pytest.raises(VoiceOverrun):
        async for chunk in speaker.speak(line):
            played.extend(chunk)
    assert len(played) == int(overrun_limit_s(line) * SPEAK_BYTES_PER_SECOND) // 2 * 2
    assert "voice overrun" in caplog.text
    # The rest of that answer is never played: the next line starts on a new connection.
    again = [c async for c in speaker.speak("Go on.")]
    await speaker.aclose()
    assert sum(len(c) for c in again) == int(0.2 * SPEAK_BYTES_PER_SECOND)
    assert first.closed and len(connect.opened) == 2


async def test_the_voice_key_is_in_a_header_and_not_in_the_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    connect = FakeConnect(FakeSocket(unstub(SPEAK["server_messages"])))
    speaker = voice(connect)
    _ = [c async for c in speaker.speak(LINE)]
    await speaker.aclose()
    assert connect.headers[0][KEY_HEADER] == KEY
    assert KEY not in connect.urls[0] and KEY not in caplog.text


SETUP: dict[str, object] = {"setupComplete": {}}
GENERATED = {"serverContent": {"generationComplete": True}}
TURN_COMPLETE = {"serverContent": {"turnComplete": True}}
REPLY_TIMEOUT_S = 0.1


async def spoken(socket: FakeSocket) -> int:
    """Speak one line with a short reply timeout, and give the bytes of audio played."""
    speaker = GeminiVoice(
        "gemini-3.8-live",
        SecretStr(KEY),
        connect=FakeConnect(socket),
        reply_timeout_s=REPLY_TIMEOUT_S,
    )

    async def drain() -> int:
        return sum([len(chunk) async for chunk in speaker.speak(LINE)])

    try:
        # The outer limit only stops a test from hanging when the voice has none.
        return await asyncio.wait_for(drain(), 2)
    finally:
        await speaker.aclose()


@pytest.mark.parametrize(
    "script",
    [
        pytest.param([SETUP, WAIT_CLOSED], id="no reply"),
        pytest.param([SETUP, audio(3.0), WAIT_CLOSED], id="stops mid-audio"),
        pytest.param([SETUP, audio(0.2), GENERATED, WAIT_CLOSED], id="turn never completes"),
    ],
)
async def test_a_voice_that_goes_silent_is_unavailable_and_dropped(script: list[object]) -> None:
    socket = FakeSocket(script)
    with pytest.raises(SpeechUnavailable):
        await spoken(socket)
    assert socket.closed


async def test_after_generation_completes_the_turn_may_take_as_long_as_the_audio() -> None:
    wait = {SLEEP: 0.4}  # longer than the reply timeout, shorter than it plus the audio
    socket = FakeSocket([SETUP, audio(0.5), GENERATED, wait, TURN_COMPLETE])
    assert await spoken(socket) == int(0.5 * SPEAK_BYTES_PER_SECOND)


async def test_a_voice_that_does_not_start_is_unavailable_and_the_next_line_reconnects() -> None:
    first = FakeSocket([WAIT_CLOSED])  # its setup never completes
    second = FakeSocket([SETUP, audio(0.2), TURN_COMPLETE])
    connect = FakeConnect(first, second)
    speaker = GeminiVoice("gemini-3.8-live", SecretStr(KEY), connect=connect, setup_timeout_s=0.05)
    with pytest.raises(SpeechUnavailable):
        _ = [c async for c in speaker.speak(LINE)]
    assert first.closed
    again = [c async for c in speaker.speak(LINE)]
    await speaker.aclose()
    assert sum(len(c) for c in again) == int(0.2 * SPEAK_BYTES_PER_SECOND)
