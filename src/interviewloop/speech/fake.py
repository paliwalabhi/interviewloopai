"""Scripted speech for tests and the scripted server. No network, no vendor."""

import array
import asyncio
import math
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from interviewloop.speech.base import (
    LISTEN_BYTES_PER_SECOND,
    SPEAK_BYTES_PER_SECOND,
    Final,
    SpeechEvent,
    SpeechStarted,
    SpeechStopped,
    SpeechUnavailable,
)

SAY_PREFIX = b"SAY:"
# A burst of sound louder than this (root mean square of 16-bit samples) is speech, and this much
# quiet after it ends the passage.
LOUD_LEVEL = 500
QUIET_MS = 600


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

    meter = None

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

    meter = None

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

    async def aclose(self) -> None:
        """There is no connection, and it costs nothing."""


def _level(pcm: bytes) -> float:
    samples = array.array("h", pcm[: len(pcm) // 2 * 2])
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


class TextInTranscription:
    """Hears text sent as audio: a frame ``b"SAY:" + words`` is one spoken passage. With
    ``lines``, a burst of sound followed by quiet is heard as the next line, in turn."""

    def __init__(self, lines: Sequence[str] = ()) -> None:
        self._heard: asyncio.Queue[SpeechEvent | None] = asyncio.Queue()
        self._lines = list(lines)
        self._next = 0
        self._speaking = False
        self._quiet_ms = 0.0

    async def send(self, pcm: bytes) -> None:
        if pcm.startswith(SAY_PREFIX):
            text = pcm[len(SAY_PREFIX) :].decode()
            for event in (SpeechStarted(), SpeechStopped(), Final(text)):
                await self._heard.put(event)
        elif self._lines:
            await self._sound(pcm)

    async def _sound(self, pcm: bytes) -> None:
        ms = len(pcm) * 1000 / LISTEN_BYTES_PER_SECOND
        if _level(pcm) >= LOUD_LEVEL:
            self._quiet_ms = 0
            if not self._speaking:
                self._speaking = True
                await self._heard.put(SpeechStarted())
            return
        if not self._speaking:
            return
        self._quiet_ms += ms
        if self._quiet_ms >= QUIET_MS:
            self._speaking = False
            line = self._lines[self._next % len(self._lines)]
            self._next += 1
            await self._heard.put(SpeechStopped())
            await self._heard.put(Final(line))

    async def close(self) -> None:
        await self._heard.put(None)

    async def events(self) -> AsyncIterator[SpeechEvent]:
        while (event := await self._heard.get()) is not None:
            yield event


class TextInSpeechToText:
    """Speech to text for tests and the fake server: the browser sends the words themselves.

    Any frame that does not start with ``SAY:`` is taken as silence, unless ``lines`` are given:
    then a burst of sound is heard as the next of them, for a browser with a fake microphone.
    """

    meter = None

    def __init__(self, *, fail: bool = False, lines: Sequence[str] = ()) -> None:
        self._fail = fail
        self._lines = tuple(lines)
        self.vocabularies: list[list[str]] = []

    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[TextInTranscription]:
        if self._fail:
            raise SpeechUnavailable("text-in speech is set to fail")
        self.vocabularies.append(list(vocabulary))
        transcription = TextInTranscription(self._lines)
        try:
            yield transcription
        finally:
            await transcription.close()
