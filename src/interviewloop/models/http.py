"""Shared plumbing for adapters that talk HTTP."""

import asyncio
import copy
import json
import re
from collections.abc import AsyncIterator, Callable
from typing import ClassVar

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from interviewloop.models.base import (
    Completion,
    InvalidModelOutput,
    ModelRequest,
    ProviderServerError,
    T,
    Usage,
)
from interviewloop.models.retry import Sleep, send_with_retry

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def json_system(request: ModelRequest, schema: type[BaseModel]) -> ModelRequest:
    """Add the schema to the system prompt. Every adapter validates the reply itself."""
    instruction = (
        "Reply with one JSON object and nothing else. It must match this JSON schema:\n"
        + json.dumps(schema.model_json_schema())
    )
    return request.model_copy(update={"system": f"{request.system}\n\n{instruction}"})


def parse_model_json(text: str, schema: type[T]) -> T:
    stripped = text.strip()
    fenced = _FENCE.match(stripped)
    if fenced:
        stripped = fenced.group(1)
    try:
        # Read the first JSON value and ignore any text after it.
        value: object = json.JSONDecoder().raw_decode(stripped)[0]
    except json.JSONDecodeError:
        value = stripped
    try:
        if isinstance(value, str):
            return schema.model_validate_json(value)
        return schema.model_validate(value)
    except ValidationError as exc:
        errors = tuple(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
        raise InvalidModelOutput("model output did not fit the schema", errors) from None


class UnparsedReply(InvalidModelOutput):
    """A reply that was billed but did not fit the schema. ``usage`` is what it cost."""

    def __init__(self, reason: str, errors: tuple[str, ...], usage: Usage) -> None:
        super().__init__(reason, errors)
        self.usage = usage


async def sse_data(response: httpx.Response) -> AsyncIterator[str]:
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            yield line[5:].strip()


class HttpProvider:
    """Subclasses build requests and read replies. This class owns retry, JSON and streams."""

    provider: ClassVar[str]

    def __init__(
        self,
        model: str,
        api_key: SecretStr,
        client: httpx.AsyncClient,
        *,
        base_url: str | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._model = model
        self._key = api_key
        self._client = client
        self._base_url = base_url
        self._sleep = sleep
        self._stream_in = 0
        self._stream_out = 0

    @property
    def spec(self) -> str:
        return f"{self.provider}:{self._model}"

    # Hooks for subclasses.
    def _build(
        self,
        request: ModelRequest,
        *,
        json_mode: bool,
        stream: bool,
        schema: dict[str, object] | None = None,
    ) -> httpx.Request:
        raise NotImplementedError

    def _read_reply(self, body: bytes) -> tuple[str, Usage, str | None]:
        raise NotImplementedError

    def _read_event(self, data: str) -> str:
        """Text in one stream event. Update ``_stream_in`` and ``_stream_out`` when it has usage."""
        raise NotImplementedError

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        prepared = json_system(request, schema)
        response = await send_with_retry(
            self._client,
            lambda: self._build(
                prepared, json_mode=True, stream=False, schema=schema.model_json_schema()
            ),
            sleep=self._sleep,
            label=self.provider,
        )
        text, usage, request_id = self._read_reply(response.content)
        try:
            value = parse_model_json(text, schema)
        except InvalidModelOutput as exc:
            raise UnparsedReply(str(exc), exc.errors, usage) from None
        return Completion(value=value, usage=usage, model=self._model, request_id=request_id)

    async def stream_text(
        self, request: ModelRequest, *, on_usage: Callable[[Usage], None] | None = None
    ) -> AsyncIterator[str]:
        """Yield the reply's text. ``on_usage`` gets the token counts once the stream has ended."""
        # ``_read_event`` keeps its counts on the object, so each stream reads into its own copy.
        reader = copy.copy(self)
        reader._stream_in = reader._stream_out = 0
        response = await send_with_retry(
            self._client,
            lambda: self._build(request, json_mode=False, stream=True),
            stream=True,
            sleep=self._sleep,
            label=self.provider,
        )
        try:
            async for data in sse_data(response):
                delta = reader._read_event(data)
                if delta:
                    yield delta
        except httpx.TransportError:
            raise ProviderServerError("the stream broke") from None
        finally:
            await response.aclose()
        if on_usage is not None:
            on_usage(Usage(input_tokens=reader._stream_in, output_tokens=reader._stream_out))

    def _json_request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: dict[str, object],
    ) -> httpx.Request:
        return self._client.build_request(method, url, headers=headers, json=body)
