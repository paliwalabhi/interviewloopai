"""The voice on Gemini: each line read word for word, and stopped if it runs too long."""

import base64
import logging

import pytest
from pydantic import SecretStr
from speech_fakes import RECORDED, FakeConnect, FakeSocket, unstub

from interviewloop.models.base import Usage
from interviewloop.speech.base import SPEAK_BYTES_PER_SECOND, VoiceOverrun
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
