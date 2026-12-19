"""Anthropic Messages API. Haiku 5.5 rejects temperature, top_p and top_k, so none are sent."""

import json

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from interviewloop.models.base import InvalidModelOutput, ModelRequest, Usage
from interviewloop.models.http import HttpProvider

BASE = "https://api.anthropic.com/v1"
VERSION = "2023-06-01"


class _X(BaseModel):
    model_config = ConfigDict(extra="ignore")


class _Block(_X):
    type: str = ""
    text: str = ""


class _Usage(_X):
    input_tokens: int = 0
    output_tokens: int = 0


class _Reply(_X):
    id: str | None = None
    content: list[_Block] = []
    usage: _Usage = _Usage()


class _Delta(_X):
    type: str = ""
    text: str = ""


class _Event(_X):
    type: str = ""
    delta: _Delta = _Delta()
    message: _Reply = _Reply()
    usage: _Usage = _Usage()


# Keywords the structured output mode rejects. We validate every reply with pydantic anyway.
_UNSUPPORTED = frozenset(
    {
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "uniqueItems",
        "discriminator",
    }
)


def anthropic_schema(node: object) -> object:
    """The JSON schema without the keywords Anthropic's structured output mode rejects."""
    if isinstance(node, dict):
        out = {
            ("anyOf" if key == "oneOf" else key): anthropic_schema(value)
            for key, value in node.items()
            if key not in _UNSUPPORTED
        }
        if out.get("type") == "object" and "additionalProperties" not in out:
            # Anthropic requires every object to say it takes no other properties.
            out["additionalProperties"] = False
        return out
    if isinstance(node, list):
        return [anthropic_schema(item) for item in node]
    return node


class AnthropicProvider(HttpProvider):
    provider = "anthropic"

    def _build(
        self,
        request: ModelRequest,
        *,
        json_mode: bool,
        stream: bool,
        schema: dict[str, object] | None = None,
    ) -> httpx.Request:
        body: dict[str, object] = {
            "model": self._model,
            "max_tokens": request.max_output_tokens,
            "system": request.system,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        }
        output_config: dict[str, object] = {}
        if request.effort is not None:
            output_config["effort"] = request.effort
        if json_mode and schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": anthropic_schema(schema)}
        if output_config:
            body["output_config"] = output_config
        if stream:
            body["stream"] = True
        headers = {
            "x-api-key": self._key.get_secret_value(),
            "anthropic-version": VERSION,
        }
        return self._json_request("POST", f"{self._base_url or BASE}/messages", headers, body)

    def _read_reply(self, body: bytes) -> tuple[str, Usage, str | None]:
        try:
            reply = _Reply.model_validate_json(body)
        except ValidationError:
            raise InvalidModelOutput("provider reply had an unexpected shape") from None
        text = "".join(b.text for b in reply.content if b.type == "text")
        if not text:
            raise InvalidModelOutput("provider returned no text")
        usage = Usage(
            input_tokens=reply.usage.input_tokens, output_tokens=reply.usage.output_tokens
        )
        return text, usage, reply.id

    def _read_event(self, data: str) -> str:
        try:
            event = _Event.model_validate(json.loads(data))
        except (ValueError, ValidationError):
            raise InvalidModelOutput("stream event had an unexpected shape") from None
        if event.type == "message_start":
            self._stream_in = event.message.usage.input_tokens
        elif event.type == "message_delta":
            self._stream_out = event.usage.output_tokens
        elif event.type == "content_block_delta" and event.delta.type == "text_delta":
            return event.delta.text
        return ""
