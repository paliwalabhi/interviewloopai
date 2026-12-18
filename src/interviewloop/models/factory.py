"""Build a provider, or the chain the app uses, from settings."""

import httpx

from interviewloop.models.anthropic import AnthropicProvider
from interviewloop.models.base import MissingKeyError, Provider, parse_spec
from interviewloop.models.chain import FallbackProvider, GuardedProvider
from interviewloop.models.gemini import GeminiProvider
from interviewloop.models.http import HttpProvider
from interviewloop.models.openai import OpenAIProvider
from interviewloop.models.openai_compatible import GroqProvider, OpenAICompatibleProvider
from interviewloop.models.retry import Sleep
from interviewloop.models.spend import PriceTable, SpendGuard, SpendLedger
from interviewloop.settings import Settings

_ADAPTERS: dict[str, type[HttpProvider]] = {
    "gemini": GeminiProvider,
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
    "groq": GroqProvider,
    "openai-compatible": OpenAICompatibleProvider,
}


def new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0))


def new_guard(settings: Settings) -> SpendGuard:
    return SpendGuard(
        SpendLedger(settings.spend_db_path), PriceTable.load(), settings.spend_cap_usd
    )


def build_adapter(
    spec: str, settings: Settings, client: httpx.AsyncClient, *, sleep: Sleep | None = None
) -> HttpProvider:
    provider, model = parse_spec(spec)
    adapter = _ADAPTERS.get(provider)
    if adapter is None:
        raise MissingKeyError(f"unknown provider {provider!r}")
    base_url = (
        settings.openai_compatible_base_url if provider in ("groq", "openai-compatible") else None
    )
    key = settings.key_for(provider)
    if sleep is None:
        return adapter(model, key, client, base_url=base_url)
    return adapter(model, key, client, base_url=base_url, sleep=sleep)


def build_provider(
    spec: str,
    settings: Settings,
    client: httpx.AsyncClient,
    guard: SpendGuard,
    *,
    sleep: Sleep | None = None,
) -> Provider:
    """One model behind the spend cap."""
    return GuardedProvider(build_adapter(spec, settings, client, sleep=sleep), guard)


def build_chain(
    spec: str,
    settings: Settings,
    client: httpx.AsyncClient,
    guard: SpendGuard,
    *,
    sleep: Sleep | None = None,
) -> Provider:
    """``spec`` first, then the fallback model once ``spec`` is out of quota."""
    primary = build_provider(spec, settings, client, guard, sleep=sleep)
    fallback = settings.fallback_spec
    if fallback is None or fallback == spec:
        return primary
    return FallbackProvider(primary, build_provider(fallback, settings, client, guard, sleep=sleep))
