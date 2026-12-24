"""Listening: the speech connection of one spoken interview (docs/voice.md).

It owns the transcription, reconnects, the audio held meanwhile, the words half heard and mute.
It reports only through the two calls it is given: a frame for the browser, and an input for
turn-taking.
"""

import asyncio
import logging
from collections import deque
from collections.abc import Awaitable, Callable, Sequence

from pydantic import BaseModel

from interviewloop.api.models import Caption, FallbackOut, VoiceReady
from interviewloop.events import SessionId
from interviewloop.speech.base import (
    INAUDIBLE,
    LISTEN_BYTES_PER_SECOND,
    Final,
    Interim,
    SpeechError,
    SpeechEvent,
    SpeechStarted,
    SpeechStopped,
    SpeechToText,
    Transcription,
)
from interviewloop.voice.floor import Heard, Input

# The log format prints the logger name, and these lines belong to the conductor's.
logger = logging.getLogger("interviewloop.voice.conductor")

SPEECH_FAILED = "Speech stopped working, so type your answers instead."
# The waits before each new try after a lost connection. When they are used up, speech is off.
RECONNECT_DELAYS_S = (0.5, 1.0, 2.0)
# Audio kept while there is no connection. The oldest goes first.
HELD_BYTES = 10 * LISTEN_BYTES_PER_SECOND


class Listening:
    def __init__(
        self,
        speech: SpeechToText,
        vocabulary: Sequence[str],
        sid: SessionId,
        reconnect_delays: tuple[float, ...],
        send: Callable[[BaseModel], None],
        report: Callable[[Input], Awaitable[None]],
    ) -> None:
        self._speech = speech
        self._vocabulary = vocabulary
        self._sid = sid
        self._delays = reconnect_delays
        self._send = send
        self._report = report
        self._transcription: Transcription | None = None
        self._listening: asyncio.Task[None] | None = None
        self._muted = False
        # Speech has worked once, so losing it is worth another try.
        self._opened = False
        # Lost connections in a row, with nothing heard between them.
        self._drops = 0
        # Audio waiting for a new connection, or None while no reconnect is under way.
        self._held: deque[bytes] | None = None
        # The words of the passage in progress that have no final yet.
        self._interim = ""
        self._speaking = False

    def mute(self) -> None:
        self._muted = True
        logger.info("voice muted session_id=%s", self._sid)
        self._held = None
        self._interim, self._speaking = "", False
        self.stop()

    def unmute(self) -> None:
        if self._muted:
            self._muted = False
            logger.info("voice unmuted session_id=%s", self._sid)
            self.listen()

    def stop(self) -> None:
        if self._listening is not None:
            self._listening.cancel()

    async def send_audio(self, data: bytes) -> None:
        if self._muted:
            return
        if self._transcription is None:
            self._hold(data)
            return
        try:
            await self._transcription.send(data)
        except SpeechError as exc:
            # The reader may not have noticed, so it is stopped and the loss handled here.
            self.stop()
            self._transcription = None
            self._held = deque([data])
            self._listening = asyncio.create_task(self._hear(lost=exc))

    def _hold(self, data: bytes) -> None:
        if self._held is not None:
            self._held.append(data)
            while sum(map(len, self._held)) > HELD_BYTES and len(self._held) > 1:
                self._held.popleft()

    def listen(self) -> None:
        if self._listening is None or self._listening.done():
            self._listening = asyncio.create_task(self._hear())

    async def _hear(self, lost: SpeechError | None = None) -> None:
        """Listen until muted or gone, opening a new connection when one is lost."""
        while True:
            if lost is not None and not await self._wait_to_reconnect(lost):
                return
            try:
                await self._listen_once()
                return
            except SpeechError as exc:
                lost = exc
                self._transcription = None

    async def _listen_once(self) -> None:
        async with self._speech.open(list(self._vocabulary)) as transcription:
            # Audio still arriving is held behind what is held already, so the order is kept.
            while self._held:
                await transcription.send(self._held[0])
                self._held.popleft()
            self._held = None
            self._opened = True
            self._transcription = transcription
            self._send(VoiceReady())
            async for event in transcription.events():
                self._drops = 0
                await self._heard(event)
            self._transcription = None

    def _log_heard(self, kind: str, text: str = "") -> None:
        """What speech to text returned, as a count. The words are never logged."""
        logger.info(
            "speech heard session_id=%s kind=%s words=%d", self._sid, kind, len(text.split())
        )

    async def _heard(self, event: SpeechEvent) -> None:
        if isinstance(event, Interim):
            if not self._interim:  # one line for each passage, not one for each interim
                self._log_heard("interim", event.text)
            self._interim = event.text
            self._send(Caption(text=event.text, final=False))
        elif isinstance(event, Final):
            self._log_heard("final", event.text)
            self._interim = ""
            self._send(Caption(text=event.text, final=True))
        elif isinstance(event, SpeechStarted):
            self._log_heard("started")
            self._speaking = True
        elif isinstance(event, SpeechStopped):
            self._log_heard("stopped")
            self._speaking = False
        await self._report(Heard(event))

    async def _wait_to_reconnect(self, exc: SpeechError) -> bool:
        """Keep the words half heard, then wait. False when speech is off."""
        delays = self._delays
        if not self._opened or self._drops >= len(delays):
            self._speech_failed(exc)
            return False
        if self._held is None:
            self._held = deque()
        logger.warning(
            "speech lost session_id=%s error=%s try=%d",
            self._sid,
            type(exc).__name__,
            self._drops + 1,
        )
        if self._interim:
            await self._heard(Final(f"{self._interim} {INAUDIBLE}"))
        if self._speaking:
            await self._heard(SpeechStopped())
        await asyncio.sleep(delays[self._drops])
        self._drops += 1
        return True

    def _speech_failed(self, exc: SpeechError) -> None:
        logger.warning("speech off session_id=%s error=%s", self._sid, type(exc).__name__)
        self._transcription = None
        self._held = None
        self._send(FallbackOut(reason=SPEECH_FAILED))
