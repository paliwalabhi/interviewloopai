"""Chat completions at any OpenAI-style base URL, such as Groq or OpenRouter."""

import json

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from interviewloop.models.base import InvalidModelOutput, ModelRequest, Usage
from interviewloop.models.http import HttpProvider


class _X(BaseModel):
    model_config = ConfigDict(extra="ignore")


class _Msg(_X):
    content: str | None = None


class _Choice(_X):
    message: _Msg = _Msg()
    delta: _Msg = _Msg()


class _Usage(_X):
    prompt_tokens: int = 0
    completion_tokens: int = 0


class _Reply(_X):
    id: str | None = None
    choices: list[_Choice] = []
    usage: _Usage | None = None


class OpenAICompatibleProvider(HttpProvider):
    provider = "openai-compatible"
    default_base_url = ""

    def _build(
        self,
        request: ModelRequest,
        *,
        json_mode: bool,
        stream: bool,
        schema: dict[str, object] | None = None,
    ) -> httpx.Request:
        messages = [{"role": "system", "content": request.system}]
        messages += [{"role": m.role, "content": m.content} for m in request.messages]
        body: dict[str, object] = {
            "model": self._model,
            "messages": messages,
            "max_completion_tokens": request.max_output_tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if stream:
            body["stream"] = True
            body["stream_options"] = {"include_usage": True}
        headers = {"Authorization": f"Bearer {self._key.get_secret_value()}"}
        base = (self._base_url or self.default_base_url).rstrip("/")
        return self._json_request("POST", f"{base}/chat/completions", headers, body)

    def _read_reply(self, body: bytes) -> tuple[str, Usage, str | None]:
        try:
            reply = _Reply.model_validate_json(body)
        except ValidationError:
            raise InvalidModelOutput("provider reply had an unexpected shape") from None
        text = (reply.choices[0].message.content or "") if reply.choices else ""
        if not text:
            raise InvalidModelOutput("provider returned no text")
        usage = reply.usage or _Usage()
        return (
            text,
            Usage(input_tokens=usage.prompt_tokens, output_tokens=usage.completion_tokens),
            reply.id,
        )

    def _read_event(self, data: str) -> str:
        if data == "[DONE]":
            return ""
        try:
            reply = _Reply.model_validate(json.loads(data))
        except (ValueError, ValidationError):
            raise InvalidModelOutput("stream event had an unexpected shape") from None
        if reply.usage is not None:
            self._stream_in = reply.usage.prompt_tokens
            self._stream_out = reply.usage.completion_tokens
        return (reply.choices[0].delta.content or "") if reply.choices else ""


class GroqProvider(OpenAICompatibleProvider):
    provider = "groq"
    default_base_url = "https://api.groq.com/openai/v1"
