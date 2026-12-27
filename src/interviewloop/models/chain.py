"""Wrap a provider with the spend cap, and chain a free provider to a paid fallback."""

import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from interviewloop.models.base import (
    Completion,
    ModelRequest,
    Provider,
    ProviderRateLimited,
    T,
)
from interviewloop.models.http import HttpProvider, UnparsedReply
from interviewloop.models.spend import SpendGuard

logger = logging.getLogger(__name__)


@dataclass
class FallbackUse:
    """Whether a call inside a ``watch_fallback`` block was sent to a fallback model."""

    used: bool = False


_watched: ContextVar[FallbackUse | None] = ContextVar("fallback_use", default=None)


@contextmanager
def watch_fallback() -> Iterator[FallbackUse]:
    """Watch the calls made inside the block, and in the tasks it starts."""
    use = FallbackUse()
    token = _watched.set(use)
    try:
        yield use
    finally:
        _watched.reset(token)


class GuardedProvider:
    """Holds the worst case of each call under the cap, then replaces it with the real usage.

    A reply that is billed and then fails to parse has a usage too. A call that ends in any other
    way, such as a timeout or a cancelled task, keeps its worst case.
    """

    def __init__(self, inner: HttpProvider, guard: SpendGuard) -> None:
        self._inner = inner
        self._guard = guard

    @property
    def spec(self) -> str:
        return self._inner.spec

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        held = self._guard.reserve(self.spec, request)
        try:
            completion = await self._inner.complete_json(request, schema)
        except UnparsedReply as exc:
            held.settle(exc.usage)
            raise
        held.settle(completion.usage)
        return completion

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        held = self._guard.reserve(self.spec, request)
        async for chunk in self._inner.stream_text(request, on_usage=held.settle):
            yield chunk


class FallbackProvider:
    """Use ``primary``. Switch to ``secondary`` only when the primary is out of quota.

    A rate limit that survives the retries means the free quota is used up. Other errors are
    not a reason to start paying, so they pass through.
    """

    def __init__(self, primary: Provider, secondary: Provider) -> None:
        self._primary = primary
        self._secondary = secondary

    @property
    def spec(self) -> str:
        return self._primary.spec

    def _fall_back(self) -> Provider:
        logger.warning(
            "primary over quota, using fallback: primary=%s fallback=%s",
            self._primary.spec,
            self._secondary.spec,
        )
        use = _watched.get()
        if use is not None:
            use.used = True
        return self._secondary

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        try:
            return await self._primary.complete_json(request, schema)
        except ProviderRateLimited:
            return await self._fall_back().complete_json(request, schema)

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        started = False
        try:
            async for chunk in self._primary.stream_text(request):
                started = True
                yield chunk
            return
        except ProviderRateLimited:
            if started:
                raise
        async for chunk in self._fall_back().stream_text(request):
            yield chunk
