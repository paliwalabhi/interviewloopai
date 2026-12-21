"""The scripted fakes behave like the protocols say, so other parts can test against them."""

import pytest

from interviewloop.speech.base import (
    Final,
    Interim,
    SpeechEvent,
    SpeechStarted,
    SpeechStopped,
    SpeechToText,
    Voice,
)
from interviewloop.speech.fake import ScriptedSpeechToText, ScriptedVoice

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_the_scripted_listener_plays_its_events_and_keeps_the_audio() -> None:
    script: list[SpeechEvent] = [SpeechStarted(), Interim("Hel"), Final("Hello."), SpeechStopped()]
    fake = ScriptedSpeechToText(script)
    listener: SpeechToText = fake
    async with listener.open(["BM25"]) as listening:
        await listening.send(b"\x00\x00")
        got = [e async for e in listening.events()]
    assert got == script
    assert fake.vocabularies == [["BM25"]]
    assert fake.audio == [b"\x00\x00"]


async def test_the_scripted_voice_reads_each_line_and_records_it() -> None:
    fake = ScriptedVoice(seconds_per_line=0.5)
    speaker: Voice = fake
    chunks = [c async for c in speaker.speak("Go on.")]
    assert sum(len(c) for c in chunks) == 24_000  # 0.5 s of 24 kHz mono, 2 bytes a sample
    assert fake.lines == ["Go on."]
