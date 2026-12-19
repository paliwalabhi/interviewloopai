"""Space model calls so the requests per minute limit holds, however many run at once."""

import asyncio
import time
from collections.abc import AsyncIterator, Callable

from interviewloop.models.base import Completion, ModelRequest, Provider, T
from interviewloop.models.retry import Sleep


class Pacer:
    """Hands out call start times at least ``interval`` seconds apart."""

    def __init__(
        self,
        interval: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._interval = interval
        self._clock = clock
        self._sleep = sleep
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = self._clock()
            start = max(now, self._next)
            self._next = start + self._interval
        if start > now:
            await self._sleep(start - now)


class PacedProvider:
    """A provider whose every call first waits for its turn."""

    def __init__(self, inner: Provider, pacer: Pacer) -> None:
        self._inner = inner
        self._pacer = pacer

    @property
    def spec(self) -> str:
        return self._inner.spec

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        await self._pacer.wait()
        return await self._inner.complete_json(request, schema)

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        await self._pacer.wait()
        async for part in self._inner.stream_text(request):
            yield part
