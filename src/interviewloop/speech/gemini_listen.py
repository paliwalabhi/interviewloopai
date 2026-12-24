"""Speech to text on the Gemini Live API.

Listening runs for a whole interview. The service sends ``goAway`` a while before it closes a
connection, so a second connection is opened then, and the audio moves to it at the next pause, or
no later than 40 seconds after. A move with no pause may lose words, so it writes ``[inaudible]``.
"""

import asyncio
import base64
import contextlib
import json
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field

from pydantic import SecretStr

from interviewloop.models.base import Usage
from interviewloop.speech.base import (
    INAUDIBLE,
    LISTEN_BYTES_PER_SECOND,
    Closing,
    Final,
    Interim,
    SpeechError,
    SpeechEvent,
    SpeechStarted,
    SpeechStopped,
    SpeechUnavailable,
)
from interviewloop.speech.gemini_live import (
    ENDPOINT,
    KEY_HEADER,
    SETUP_TIMEOUT_S,
    Connect,
    Socket,
    SocketClosed,
    _Message,
    _ms_left,
    _parse,
    _setup,
    _usage,
    logger,
    websocket_connect,
)
from interviewloop.speech.meter import SpeechMeter

LISTEN_MIME = "audio/pcm;rate=16000"
LANGUAGE = "en-US"
FORCED_MOVE_S = 40.0
# How long an old connection may still deliver its last words after the audio moved away.
DRAIN_S = 2.0


@dataclass
class _Connection:
    socket: Socket
    context: AbstractAsyncContextManager[Socket]
    reader: "asyncio.Task[None] | None" = None
    last_interim: str = ""
    moved_from: bool = False


@dataclass
class _Move:
    """A move to a new connection after ``goAway``."""

    opening: "asyncio.Task[_Connection]"
    deadline: "asyncio.Task[None]"
    paused: bool = False
    forced: bool = False
    waiting: list[bytes] = field(default_factory=list)


class GeminiTranscription:
    def __init__(
        self,
        owner: "GeminiSpeechToText",
        vocabulary: list[str],
    ) -> None:
        self._owner = owner
        self._vocabulary = list(vocabulary)
        self._events: asyncio.Queue[SpeechEvent | SpeechError] = asyncio.Queue()
        self._current: _Connection | None = None
        self._move: _Move | None = None
        self._old: list[_Connection] = []
        self._tasks: set[asyncio.Task[None]] = set()
        self._closing = False

    def _setup_message(self) -> dict[str, object]:
        transcription: dict[str, object] = {"languageCodes": [LANGUAGE]}
        if self._vocabulary:
            transcription["customVocabulary"] = self._vocabulary
        return {
            "setup": {
                "model": f"models/{self._owner.model}",
                "generationConfig": {"responseModalities": ["TEXT"]},
                "inputAudioTranscription": transcription,
            }
        }

    async def _open(self) -> _Connection:
        context = self._owner.connect(ENDPOINT, {KEY_HEADER: self._owner.key.get_secret_value()})
        socket = await context.__aenter__()
        try:
            await _setup(socket, self._setup_message(), self._owner.setup_timeout_s)
        except BaseException:
            await context.__aexit__(None, None, None)
            raise
        conn = _Connection(socket, context)
        conn.reader = asyncio.create_task(self._read(conn))
        return conn

    async def start(self) -> None:
        self._current = await self._open()

    async def send(self, pcm: bytes) -> None:
        self._owner.count_audio(len(pcm) / LISTEN_BYTES_PER_SECOND)
        move = self._move
        if move is not None and (move.paused or move.forced):
            move.waiting.append(pcm)  # sent on the new connection once it is ready
            return
        conn = self._current
        if conn is None:
            raise SpeechUnavailable("speech is not open")
        try:
            await conn.socket.send(_audio(pcm))
        except SocketClosed:
            if move is None:
                raise SpeechUnavailable("the speech connection closed") from None
            move.waiting.append(pcm)

    async def events(self) -> AsyncIterator[SpeechEvent]:
        while True:
            item = await self._events.get()
            if isinstance(item, SpeechError):
                raise item
            yield item

    async def _read(self, conn: _Connection) -> None:
        try:
            while True:
                self._handle(conn, _parse(await conn.socket.recv()))
        except SocketClosed as exc:
            if conn is self._current and not self._closing:
                logger.warning("speech connection dropped code=%s", exc.code)
                self._events.put_nowait(SpeechUnavailable("the speech connection closed"))

    def _handle(self, conn: _Connection, message: _Message) -> None:
        if (usage := _usage(message)) is not None:
            self._owner.count_usage(usage)
        content = message.server_content
        if conn.moved_from:
            # The audio has moved on. Only the last words of this connection still count.
            if content and content.input_transcription and content.input_transcription.text:
                self._events.put_nowait(Final(content.input_transcription.text))
            return
        if message.voice_activity is not None:
            if message.voice_activity.type == "ACTIVITY_START":
                self._events.put_nowait(SpeechStarted())
            elif message.voice_activity.type == "ACTIVITY_END":
                self._events.put_nowait(SpeechStopped())
                if self._move is not None:
                    self._move.paused = True
                    self._try_move()
        if content is not None:
            interim = content.interim_input_transcription
            if interim is not None and interim.text and interim.text != conn.last_interim:
                conn.last_interim = interim.text
                self._events.put_nowait(Interim(interim.text))
            final = content.input_transcription
            if final is not None and final.text:
                conn.last_interim = ""
                self._events.put_nowait(Final(final.text))
        if message.go_away is not None and self._move is None:
            ms = _ms_left(message.go_away)
            self._events.put_nowait(Closing(ms_left=ms))
            logger.info("speech connection closing ms_left=%d", ms)
            opening = asyncio.create_task(self._open())
            opening.add_done_callback(lambda _: self._try_move())
            self._move = _Move(opening=opening, deadline=asyncio.create_task(self._force_later()))

    async def _force_later(self) -> None:
        await asyncio.sleep(self._owner.forced_move_s)
        if self._move is not None:
            self._move.forced = True
            self._try_move()

    def _try_move(self) -> None:
        move = self._move
        if move is None or not (move.paused or move.forced) or not move.opening.done():
            return
        self._move = None
        move.deadline.cancel()
        if move.opening.cancelled() or move.opening.exception() is not None:
            self._events.put_nowait(SpeechUnavailable("the next speech connection did not start"))
            return
        old, self._current = self._current, move.opening.result()
        forced = move.forced and not move.paused
        logger.info("speech connection moved forced=%s", forced)
        if forced:
            self._events.put_nowait(Final(INAUDIBLE))
        if old is not None:
            old.moved_from = True
            self._old.append(old)
            self._spawn(self._drain(old))
        self._spawn(self._flush(self._current, move.waiting))

    async def _flush(self, conn: _Connection, waiting: list[bytes]) -> None:
        try:
            for pcm in waiting:
                await conn.socket.send(_audio(pcm))
        except SocketClosed:
            self._events.put_nowait(SpeechUnavailable("the speech connection closed"))

    async def _drain(self, conn: _Connection) -> None:
        await asyncio.sleep(DRAIN_S)
        await self._shut(conn)

    async def _shut(self, conn: _Connection) -> None:
        if conn.reader is not None:
            conn.reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await conn.reader
        await conn.context.__aexit__(None, None, None)

    def _spawn(self, work: Coroutine[object, object, None]) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def close(self) -> None:
        self._closing = True
        for task in list(self._tasks):
            task.cancel()
        conns = [*self._old, *([self._current] if self._current else [])]
        if self._move is not None:
            self._move.deadline.cancel()
            opening = self._move.opening
            if not opening.done():
                opening.cancel()
            with contextlib.suppress(BaseException):
                conns.append(await opening)
        for conn in conns:
            with contextlib.suppress(SocketClosed):
                await self._shut(conn)
        self._owner.finish()


def _audio(pcm: bytes) -> str:
    return json.dumps(
        {
            "realtimeInput": {
                "audio": {"data": base64.b64encode(pcm).decode(), "mimeType": LISTEN_MIME}
            }
        }
    )


class GeminiSpeechToText:
    def __init__(
        self,
        model: str,
        api_key: SecretStr,
        *,
        connect: Connect = websocket_connect,
        meter: SpeechMeter | None = None,
        on_usage: Callable[[Usage], None] | None = None,
        setup_timeout_s: float = SETUP_TIMEOUT_S,
        forced_move_s: float = FORCED_MOVE_S,
    ) -> None:
        self.model = model
        self.key = api_key
        self.connect = connect
        self.setup_timeout_s = setup_timeout_s
        self.forced_move_s = forced_move_s
        self._meter = meter
        self._on_usage = on_usage

    def count_usage(self, usage: Usage) -> None:
        if self._meter is not None:
            self._meter.record(usage)
        if self._on_usage is not None:
            self._on_usage(usage)

    def count_audio(self, seconds: float) -> None:
        if self._meter is not None:
            self._meter.audio_in(seconds)

    def finish(self) -> None:
        if self._meter is not None:
            self._meter.close()

    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[GeminiTranscription]:
        listening = GeminiTranscription(self, vocabulary)
        await listening.start()
        try:
            yield listening
        finally:
            await listening.close()
