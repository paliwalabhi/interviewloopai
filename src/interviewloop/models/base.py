"""Types every provider adapter shares."""

from collections.abc import AsyncIterator
from typing import Generic, Literal, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T", bound=BaseModel)


class ChatMessage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    role: Literal["user", "assistant"]
    content: str


class ModelRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    system: str
    messages: list[ChatMessage]
    max_output_tokens: int
    # Anthropic only. Other providers ignore it.
    effort: Literal["low", "medium", "high"] | None = None


class Usage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    input_tokens: int
    output_tokens: int


class Completion(BaseModel, Generic[T]):
    value: T
    usage: Usage
    model: str
    request_id: str | None = None


class Provider(Protocol):
    """One model on one provider. ``spec`` looks like ``gemini:gemini-3.1-flash-lite``."""

    @property
    def spec(self) -> str: ...

    def stream_text(self, request: ModelRequest) -> AsyncIterator[str]: ...

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]: ...


class ProviderError(Exception):
    """Base of every model error. It never carries a prompt, a response body or a key."""


class ProviderTimeout(ProviderError):
    pass


class ProviderRateLimited(ProviderError):
    def __init__(self, retry_after: float | None) -> None:
        super().__init__("provider rate limit reached")
        self.retry_after = retry_after


class ProviderServerError(ProviderError):
    pass


class ProviderAuthError(ProviderError):
    pass


class ProviderRequestError(ProviderError):
    def __init__(self, status: int) -> None:
        super().__init__(f"provider rejected the request (HTTP {status})")
        self.status = status


class InvalidModelOutput(ProviderError):
    """The text was not JSON or did not fit the schema. ``errors`` holds locations and
    messages only, never the model text."""

    def __init__(self, reason: str, errors: tuple[str, ...] = ()) -> None:
        super().__init__(reason)
        self.errors = errors


class SpendCapReached(ProviderError):
    pass


class UnpricedModel(SpendCapReached):
    """A model missing from ``prices.toml`` is refused, so a new paid model cannot slip in."""


class MissingKeyError(ProviderError):
    pass


def parse_spec(spec: str) -> tuple[str, str]:
    provider, sep, model = spec.partition(":")
    if not sep or not provider or not model:
        # The value is left out: a key pasted into a model setting by mistake would be printed.
        raise ValueError("model spec must look like provider:model")
    return provider, model
