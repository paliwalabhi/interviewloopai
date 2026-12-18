"""Send one HTTP request with a timeout, a bounded number of retries and backoff."""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable

import httpx

from interviewloop.models.base import (
    ProviderAuthError,
    ProviderError,
    ProviderRateLimited,
    ProviderRequestError,
    ProviderServerError,
    ProviderTimeout,
)

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
MAX_RETRY_AFTER_S = 60.0
BACKOFF_S = (1.0, 2.0)

Sleep = Callable[[float], Awaitable[None]]


def _jitter() -> float:
    return random.uniform(0.0, 0.25)  # noqa: S311


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after")
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


def _classify(response: httpx.Response) -> ProviderError:
    status = response.status_code
    if status in (401, 403):
        return ProviderAuthError(f"provider refused the key (HTTP {status})")
    if status == 429:
        return ProviderRateLimited(_retry_after(response))
    if status >= 500:
        return ProviderServerError(f"provider error (HTTP {status})")
    return ProviderRequestError(status)


def _delay(error: ProviderError, attempt: int) -> float | None:
    """Seconds to wait before the next attempt, or None when waiting is pointless."""
    if isinstance(error, ProviderRateLimited) and error.retry_after is not None:
        if error.retry_after > MAX_RETRY_AFTER_S:
            return None
        return error.retry_after
    if isinstance(error, ProviderTimeout | ProviderServerError | ProviderRateLimited):
        return BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)] + _jitter()
    return None


async def send_with_retry(
    client: httpx.AsyncClient,
    build: Callable[[], httpx.Request],
    *,
    stream: bool = False,
    sleep: Sleep = asyncio.sleep,
    label: str = "provider",
) -> httpx.Response:
    attempt = 0
    while True:
        attempt += 1
        error: ProviderError
        try:
            response = await client.send(build(), stream=stream)
        except httpx.TimeoutException:
            error = ProviderTimeout("provider did not answer in time")
        except httpx.TransportError:
            error = ProviderServerError("could not reach the provider")
        else:
            if response.is_success:
                return response
            error = _classify(response)
            await response.aread()
            await response.aclose()
        delay = _delay(error, attempt)
        logger.warning(
            "model call failed: provider=%s attempt=%d error=%s",
            label,
            attempt,
            type(error).__name__,
        )
        if delay is None or attempt >= MAX_ATTEMPTS:
            raise error from None
        await sleep(delay)
