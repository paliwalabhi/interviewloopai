"""Wrap a provider with the spend cap, and chain a free provider to a paid fallback."""

import logging
from collections.abc import AsyncIterator

from interviewloop.models.base import (
    Completion,
    ModelRequest,
    Provider,
    ProviderRateLimited,
    ProviderTimeout,
    T,
    Usage,
)
from interviewloop.models.http import HttpProvider, UnparsedReply
from interviewloop.models.spend import SpendGuard, estimate_input_tokens, worst_case_usage

logger = logging.getLogger(__name__)


class GuardedProvider:
    """Checks the cap before each call and records the real usage after it.

    A reply that is billed and then fails to parse is recorded too, and a call that times out is
    recorded at its worst case, because the provider may have billed it.
    """

    def __init__(self, inner: HttpProvider, guard: SpendGuard) -> None:
        self._inner = inner
        self._guard = guard

    @property
    def spec(self) -> str:
        return self._inner.spec

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self._guard.check(self.spec, request)
        try:
            completion = await self._inner.complete_json(request, schema)
        except UnparsedReply as exc:
            self._guard.record(self.spec, exc.usage)
            raise
        except ProviderTimeout:
            self._guard.record(self.spec, worst_case_usage(request))
            raise
        self._guard.record(self.spec, completion.usage)
        return completion

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        self._guard.check(self.spec, request)
        chars = 0
        try:
            async for chunk in self._inner.stream_text(request):
                chars += len(chunk)
                yield chunk
        finally:
            usage = self._inner.last_stream_usage
            if usage is None or (usage.input_tokens == 0 and usage.output_tokens == 0):
                usage = Usage(
                    input_tokens=estimate_input_tokens(request), output_tokens=chars // 4 + 1
                )
            self._guard.record(self.spec, usage)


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

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        try:
            return await self._primary.complete_json(request, schema)
        except ProviderRateLimited:
            logger.warning(
                "primary over quota, using fallback: primary=%s fallback=%s",
                self._primary.spec,
                self._secondary.spec,
            )
            return await self._secondary.complete_json(request, schema)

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
        logger.warning(
            "primary over quota, using fallback: primary=%s fallback=%s",
            self._primary.spec,
            self._secondary.spec,
        )
        async for chunk in self._secondary.stream_text(request):
            yield chunk
