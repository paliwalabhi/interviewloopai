"""The fake speech to text that the tests and the fake server use: words sent as text, or a burst
of sound heard as the next scripted line."""

import array

import pytest

from interviewloop.speech.base import Final, SpeechEvent, SpeechStarted, SpeechStopped
from interviewloop.speech.fake import TextInSpeechToText

pytestmark = pytest.mark.anyio

FRAME = 1600  # 100 ms at 16 kHz


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def frame(level: int) -> bytes:
    return array.array("h", [level if i % 2 else -level for i in range(FRAME)]).tobytes()


async def heard(speech: TextInSpeechToText, frames: list[bytes], count: int) -> list[SpeechEvent]:
    out: list[SpeechEvent] = []
    async with speech.open([]) as transcription:
        for pcm in frames:
            await transcription.send(pcm)
        async for event in transcription.events():
            out.append(event)
            if len(out) == count:
                break
    return out


async def test_words_sent_as_text_are_one_passage() -> None:
    events = await heard(TextInSpeechToText(), [b"SAY:Several agents share one case."], 3)
    assert events == [SpeechStarted(), SpeechStopped(), Final("Several agents share one case.")]


async def test_a_burst_of_sound_is_heard_as_the_next_line_once_quiet_returns() -> None:
    speech = TextInSpeechToText(lines=("First point.", "Second point."))
    loud, quiet = frame(8000), frame(0)
    frames = [*[loud] * 5, *[quiet] * 7, *[loud] * 3, *[quiet] * 7]
    events = await heard(speech, frames, 6)
    assert events == [
        SpeechStarted(),
        SpeechStopped(),
        Final("First point."),
        SpeechStarted(),
        SpeechStopped(),
        Final("Second point."),
    ]


async def test_without_lines_sound_is_silence() -> None:
    speech = TextInSpeechToText()
    async with speech.open([]) as transcription:
        for _ in range(20):
            await transcription.send(frame(8000))
        await transcription.send(b"SAY:only this")
        events = []
        async for event in transcription.events():
            events.append(event)
            if len(events) == 3:
                break
    assert events[-1] == Final("only this")
