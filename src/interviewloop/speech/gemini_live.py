"""The Gemini Live API over a WebSocket: the connection and the server's messages.

Speech to text and the voice use the same endpoint. The key goes in the ``x-goog-api-key`` header,
never in the URL. The message shapes follow real messages recorded on 2026-12-21
(``tests/speech/gemini_messages.json``).
"""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Protocol

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic.alias_generators import to_camel
from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from interviewloop.models.base import Usage
from interviewloop.speech.base import SpeechUnavailable

# One name for all the Gemini modules, so log lines do not change with the file they come from.
logger = logging.getLogger("interviewloop.speech.gemini")
# The WebSocket library logs request headers at debug level, and the key is a header, so its
# logger never goes below warnings.
_SOCKET_LOG = logging.getLogger("interviewloop.speech.socket")
_SOCKET_LOG.setLevel(logging.WARNING)

ENDPOINT = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)
KEY_HEADER = "x-goog-api-key"
SETUP_TIMEOUT_S = 10.0
MAX_MESSAGE_BYTES = 16 * 1024 * 1024


class SocketClosed(Exception):
    def __init__(self, code: int | None) -> None:
        super().__init__(f"connection closed (code {code})")
        self.code = code


class Socket(Protocol):
    async def send(self, message: str) -> None: ...

    async def recv(self) -> str | bytes: ...

    async def close(self) -> None: ...


Connect = Callable[[str, dict[str, str]], AbstractAsyncContextManager[Socket]]


class _WebSocket:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def send(self, message: str) -> None:
        try:
            await self._conn.send(message)  # type: ignore[attr-defined]
        except ConnectionClosed as exc:
            raise SocketClosed(exc.rcvd.code if exc.rcvd else None) from None

    async def recv(self) -> str | bytes:
        try:
            got: str | bytes = await self._conn.recv()  # type: ignore[attr-defined]
        except ConnectionClosed as exc:
            raise SocketClosed(exc.rcvd.code if exc.rcvd else None) from None
        return got

    async def close(self) -> None:
        await self._conn.close()  # type: ignore[attr-defined]


@asynccontextmanager
async def websocket_connect(url: str, headers: dict[str, str]) -> AsyncIterator[Socket]:
    """A real WebSocket. Errors name only their type, so no header or URL ends up in a message."""
    try:
        conn = await ws_connect(
            url,
            additional_headers=headers,
            logger=_SOCKET_LOG,
            open_timeout=SETUP_TIMEOUT_S,
            max_size=MAX_MESSAGE_BYTES,
        )
    except (OSError, TimeoutError, InvalidHandshake) as exc:
        raise SpeechUnavailable(f"could not connect to speech ({type(exc).__name__})") from None
    try:
        yield _WebSocket(conn)
    finally:
        await conn.close()


# Server messages. Only the fields used here are read, and anything else is ignored.
class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")


class _Text(_Model):
    text: str = ""


class _Activity(_Model):
    type: str = ""


class _Inline(_Model):
    mime_type: str = ""
    data: str = ""


class _Part(_Model):
    inline_data: _Inline | None = None


class _Turn(_Model):
    parts: list[_Part] = []


class _Content(_Model):
    interim_input_transcription: _Text | None = None
    input_transcription: _Text | None = None
    model_turn: _Turn | None = None
    generation_complete: bool = False
    turn_complete: bool = False


class _GoAway(_Model):
    time_left: str = "0s"


class _Usage(_Model):
    prompt_token_count: int = 0
    response_token_count: int = 0
    thoughts_token_count: int = 0


class _Message(_Model):
    setup_complete: dict[str, object] | None = None
    server_content: _Content | None = None
    voice_activity: _Activity | None = None
    go_away: _GoAway | None = None
    usage_metadata: _Usage | None = None


_SECONDS = re.compile(r"^(\d+(?:\.\d+)?)s$")


def _parse(raw: str | bytes) -> _Message:
    try:
        return _Message.model_validate_json(raw)
    except ValidationError:
        logger.warning("speech message unreadable bytes=%d", len(raw))
        return _Message()


def _usage(message: _Message) -> Usage | None:
    meta = message.usage_metadata
    if meta is None:
        return None
    return Usage(
        input_tokens=meta.prompt_token_count,
        output_tokens=meta.response_token_count + meta.thoughts_token_count,
    )


def _ms_left(go_away: _GoAway) -> int:
    found = _SECONDS.match(go_away.time_left)
    return round(float(found.group(1)) * 1000) if found else 0


async def _setup(socket: Socket, message: dict[str, object], timeout_s: float) -> None:
    try:
        await socket.send(json.dumps(message))
        async with asyncio.timeout(timeout_s):
            while _parse(await socket.recv()).setup_complete is None:
                pass
    except (SocketClosed, TimeoutError):
        raise SpeechUnavailable("speech did not start") from None
