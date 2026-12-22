"""Scripted speech for tests and the scripted server. No network, no vendor."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from interviewloop.speech.base import (
    SPEAK_BYTES_PER_SECOND,
    Final,
    SpeechEvent,
    SpeechStarted,
    SpeechStopped,
    SpeechUnavailable,
)

SAY_PREFIX = b"SAY:"


class ScriptedTranscription:
    def __init__(self, script: Sequence[SpeechEvent], audio: list[bytes]) -> None:
        self._script = list(script)
        self._audio = audio

    async def send(self, pcm: bytes) -> None:
        self._audio.append(pcm)

    async def events(self) -> AsyncIterator[SpeechEvent]:
        for event in self._script:
            yield event


class ScriptedSpeechToText:
    """Plays fixed events for each connection, and keeps the audio and vocabulary it was given."""

    def __init__(self, script: Sequence[SpeechEvent] = (), *, fail: bool = False) -> None:
        self._script = list(script)
        self._fail = fail
        self.vocabularies: list[list[str]] = []
        self.audio: list[bytes] = []

    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[ScriptedTranscription]:
        if self._fail:
            raise SpeechUnavailable("scripted speech is set to fail")
        self.vocabularies.append(list(vocabulary))
        yield ScriptedTranscription(self._script, self.audio)


class ScriptedVoice:
    """Silence of a fixed length for each line, and a record of the lines."""

    def __init__(self, seconds_per_line: float = 0.5, *, fail: bool = False) -> None:
        self._bytes = int(seconds_per_line * SPEAK_BYTES_PER_SECOND) // 2 * 2
        self._fail = fail
        self.lines: list[str] = []

    async def speak(self, text: str) -> AsyncIterator[bytes]:
        if self._fail:
            raise SpeechUnavailable("scripted voice is set to fail")
        self.lines.append(text)
        chunk = SPEAK_BYTES_PER_SECOND // 10
        left = self._bytes
        while left > 0:
            size = min(chunk, left)
            left -= size
            yield b"\x00" * size


class TextInTranscription:
    """Hears text sent as audio: a frame ``b"SAY:" + words`` is one spoken passage."""

    def __init__(self) -> None:
        self._heard: asyncio.Queue[SpeechEvent | None] = asyncio.Queue()

    async def send(self, pcm: bytes) -> None:
        if pcm.startswith(SAY_PREFIX):
            text = pcm[len(SAY_PREFIX) :].decode()
            for event in (SpeechStarted(), SpeechStopped(), Final(text)):
                await self._heard.put(event)

    async def close(self) -> None:
        await self._heard.put(None)

    async def events(self) -> AsyncIterator[SpeechEvent]:
        while (event := await self._heard.get()) is not None:
            yield event


class TextInSpeechToText:
    """Speech to text for tests and the fake server: the browser sends the words themselves.

    Any frame that does not start with ``SAY:`` is taken as silence.
    """

    def __init__(self, *, fail: bool = False) -> None:
        self._fail = fail
        self.vocabularies: list[list[str]] = []

    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[TextInTranscription]:
        if self._fail:
            raise SpeechUnavailable("text-in speech is set to fail")
        self.vocabularies.append(list(vocabulary))
        transcription = TextInTranscription()
        try:
            yield transcription
        finally:
            await transcription.close()
