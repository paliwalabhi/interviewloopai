"""A scripted WebSocket and the recorded Gemini messages, shared by the speech tests."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from interviewloop.speech.gemini import SocketClosed

RECORDED: dict[str, Any] = json.loads((Path(__file__).parent / "gemini_messages.json").read_text())
_STUB = re.compile(r"^<base64, (\d+) chars>$")

# A step that holds the script until this socket has received so many audio messages.
WAIT_AUDIO = "__wait_audio__"
# A step that holds the script until the socket is closed.
WAIT_CLOSED = "__wait_closed__"
# A step that delays the next message by so many seconds.
SLEEP = "__sleep__"


def unstub(message: Any) -> Any:
    """Replace "<base64, N chars>" audio stubs with N characters of valid base64 (silence)."""
    if isinstance(message, dict):
        return {k: unstub(v) for k, v in message.items()}
    if isinstance(message, list):
        return [unstub(v) for v in message]
    if isinstance(message, str) and (found := _STUB.match(message)):
        return "A" * int(found.group(1))
    return message


class FakeSocket:
    """Plays a script of server messages and records what the client sends."""

    def __init__(self, script: Sequence[Any], close_code: int | None = None) -> None:
        self._script = list(script)
        self._close_code = close_code
        self.sent: list[dict[str, Any]] = []
        self.closed = False
        self._changed = asyncio.Condition()

    @property
    def audio(self) -> list[dict[str, Any]]:
        return [m for m in self.sent if "audio" in m.get("realtimeInput", {})]

    async def send(self, message: str) -> None:
        if self.closed:
            raise SocketClosed(None)
        self.sent.append(json.loads(message))
        async with self._changed:
            self._changed.notify_all()

    async def recv(self) -> str:
        while True:
            if self.closed:
                raise SocketClosed(self._close_code)
            if not self._script:
                self.closed = True
                raise SocketClosed(self._close_code)
            step = self._script[0]
            if isinstance(step, dict) and WAIT_AUDIO in step:
                if len(self.audio) < step[WAIT_AUDIO]:
                    async with self._changed:
                        await self._changed.wait()
                    continue
                self._script.pop(0)
                continue
            if isinstance(step, dict) and SLEEP in step:
                await asyncio.sleep(step[SLEEP])
                self._script.pop(0)
                continue
            if step == WAIT_CLOSED:
                async with self._changed:
                    await self._changed.wait()
                continue
            self._script.pop(0)
            return json.dumps(step)

    async def close(self) -> None:
        self.closed = True
        async with self._changed:
            self._changed.notify_all()


class FakeConnect:
    """Hands out the scripted sockets in order and records each URL and its headers."""

    def __init__(self, *sockets: FakeSocket) -> None:
        self.sockets = list(sockets)
        self.opened: list[FakeSocket] = []
        self.urls: list[str] = []
        self.headers: list[dict[str, str]] = []

    @asynccontextmanager
    async def __call__(self, url: str, headers: dict[str, str]) -> AsyncIterator[FakeSocket]:
        self.urls.append(url)
        self.headers.append(dict(headers))
        socket = self.sockets.pop(0)
        self.opened.append(socket)
        try:
            yield socket
        finally:
            await socket.close()
