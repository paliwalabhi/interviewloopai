"""What every speech adapter shares: the events of listening, and the two interfaces."""

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Protocol

from interviewloop.speech.meter import SpeechMeter

LISTEN_RATE = 16_000  # Hz, mono, signed 16-bit little-endian
SPEAK_RATE = 24_000
SAMPLE_BYTES = 2
LISTEN_BYTES_PER_SECOND = LISTEN_RATE * SAMPLE_BYTES
SPEAK_BYTES_PER_SECOND = SPEAK_RATE * SAMPLE_BYTES
# Written into a turn where words may have been lost, such as a forced move to a new connection.
INAUDIBLE = "[inaudible]"


@dataclass(frozen=True)
class SpeechStarted:
    pass


@dataclass(frozen=True)
class Interim:
    """Words so far, which may still change. Optional: a local engine sends none."""

    text: str


@dataclass(frozen=True)
class Final:
    text: str


@dataclass(frozen=True)
class SpeechStopped:
    pass


@dataclass(frozen=True)
class Closing:
    """The service will close this connection in ``ms_left``. The adapter moves on by itself."""

    ms_left: int


SpeechEvent = SpeechStarted | Interim | Final | SpeechStopped | Closing


class SpeechError(Exception):
    """Base of every speech error. It never carries audio, a transcript or a key."""


class SpeechUnavailable(SpeechError):
    """Speech cannot start or has stopped. The candidate types instead."""


class VoiceOverrun(SpeechError):
    """The voice ran longer than its line allows, so the rest of it is not played."""


class Transcription(Protocol):
    async def send(self, pcm: bytes) -> None:
        """16 kHz mono s16le audio."""
        ...

    def events(self) -> AsyncIterator[SpeechEvent]: ...


class SpeechToText(Protocol):
    @property
    def meter(self) -> SpeechMeter | None:
        """What counts its use against the spending cap. None when it can cost nothing."""
        ...

    def open(self, vocabulary: list[str]) -> AbstractAsyncContextManager[Transcription]: ...


class Voice(Protocol):
    @property
    def meter(self) -> SpeechMeter | None: ...

    def speak(self, text: str) -> AsyncIterator[bytes]:
        """24 kHz mono s16le audio of exactly this text."""
        ...

    async def aclose(self) -> None:
        """Close any connection and count the audio used so far. The next line opens it again."""
        ...
