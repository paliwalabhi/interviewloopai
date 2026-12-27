"""Playback: what one spoken interview sends to the browser (docs/voice.md).

It owns the outbox, the streaming of audio, the voice lock, the fixed lines kept in memory and
which lines are stopped or fully sent. It writes nothing. A voice that fails is reported through
the call it is given.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass

from pydantic import BaseModel
from starlette.websockets import WebSocket

from interviewloop.events import SessionId
from interviewloop.session import HINT_OFFER_TEXT
from interviewloop.speech.base import SPEAK_BYTES_PER_SECOND, SpeechError, Voice
from interviewloop.voice import policy

# The log format prints the logger name, and these lines belong to the conductor's.
logger = logging.getLogger("interviewloop.voice.conductor")

# A line whose audio has not all arrived is taken to last this long per character.
CHARS_PER_SECOND = 14
# How long after a line's length the browser may take to report its end.
REPORT_MARGIN_MS = 5_000
FIXED_LINES = (
    policy.GO_ON_LINE,
    policy.TAKE_YOUR_TIME_LINE,
    policy.FIVE_MINUTES_LINE,
    HINT_OFFER_TEXT,
)


@dataclass(frozen=True)
class _Audio:
    utterance: int
    chunks: AsyncGenerator[bytes]


class Playback:
    def __init__(
        self,
        voice: Voice,
        sid: SessionId,
        failed: Callable[[int], Awaitable[None]],
    ) -> None:
        self._voice = voice
        self._sid = sid
        self._voice_failed = failed
        self._outbox: asyncio.Queue[str | _Audio] = asyncio.Queue()
        self._stopped: set[int] = set()
        self._audio_bytes: dict[int, int] = {}
        self._audio_done: set[int] = set()
        # At the last tick that found new audio sent: its bytes so far, and the time.
        self._last_audio: dict[int, tuple[int, int]] = {}
        self._fixed: dict[str, bytes] = {}
        self._voice_lock = asyncio.Lock()

    def send(self, frame: BaseModel) -> None:
        self._outbox.put_nowait(frame.model_dump_json())

    def say(self, utterance: int, text: str) -> None:
        """Queue a line's audio, behind the frames already queued."""
        self._outbox.put_nowait(_Audio(utterance, self._audio_of(text)))

    def stop(self, utterance: int) -> None:
        self._stopped.add(utterance)

    def sent(self, utterance: int) -> bool:
        """Whether all of the line's audio has been sent, or never will be."""
        return utterance in self._audio_done

    def report_overdue(self, utterance: int, text: str, now_ms: int) -> bool:
        """Whether the browser should have reported this line's end by now. Asked at every tick.
        The wait covers the whole line from its last audio: how much had played by then is not
        known. It does not start at the end of the voice's turn, which can come much later."""
        sent_bytes = self._audio_bytes.get(utterance, 0)
        seen_bytes, since_ms = self._last_audio.get(utterance, (-1, now_ms))
        if seen_bytes != sent_bytes:
            since_ms = now_ms
            self._last_audio[utterance] = (sent_bytes, now_ms)
        due_ms = since_ms + self.audio_ms(utterance, text) + REPORT_MARGIN_MS
        return self.sent(utterance) and now_ms >= due_ms

    async def send_all(self, ws: WebSocket) -> None:
        while True:
            item = await self._outbox.get()
            if isinstance(item, str):
                await ws.send_text(item)
            else:
                await self._play(ws, item)

    async def _play(self, ws: WebSocket, audio: _Audio) -> None:
        sent = 0
        try:
            async with self._voice_lock, contextlib.aclosing(audio.chunks) as chunks:
                async for chunk in chunks:
                    if audio.utterance in self._stopped:
                        return
                    sent += len(chunk)
                    self._audio_bytes[audio.utterance] = sent
                    await ws.send_bytes(chunk)
            self._audio_done.add(audio.utterance)
        except SpeechError as exc:
            # The text was shown with the say frame, so the line counts as said.
            logger.warning("voice failed session_id=%s error=%s", self._sid, type(exc).__name__)
            self._audio_done.add(audio.utterance)
            await self._voice_failed(audio.utterance)

    async def _audio_of(self, text: str) -> AsyncGenerator[bytes]:
        cached = self._fixed.get(text)
        if cached is not None:
            step_bytes = SPEAK_BYTES_PER_SECOND // 10
            for start in range(0, len(cached), step_bytes):
                yield cached[start : start + step_bytes]
            return
        async for chunk in self._voice.speak(text):
            yield chunk

    async def prepare_fixed_lines(self) -> None:
        """Speak the fixed lines once, so they play from memory with no wait."""
        for line in FIXED_LINES:
            try:
                async with self._voice_lock:
                    audio = b"".join([c async for c in self._voice.speak(line)])
            except SpeechError as exc:
                logger.warning(
                    "fixed line not prepared session_id=%s error=%s", self._sid, type(exc).__name__
                )
                return
            self._fixed[line] = audio

    def audio_ms(self, utterance: int, text: str) -> int:
        if utterance in self._audio_done:
            return self._audio_bytes.get(utterance, 0) * 1000 // SPEAK_BYTES_PER_SECOND
        return len(text) * 1000 // CHARS_PER_SECOND
