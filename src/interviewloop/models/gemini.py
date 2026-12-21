"""Google Gemini over generateContent."""

import json

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from interviewloop.models.base import InvalidModelOutput, ModelRequest, Usage
from interviewloop.models.http import HttpProvider

BASE = "https://generativelanguage.googleapis.com/v1beta"


class _X(BaseModel):
    model_config = ConfigDict(extra="ignore")


class _Part(_X):
    text: str = ""
    thought: bool = False  # the model's reasoning, which is not part of its answer


class _Content(_X):
    parts: list[_Part] = []


class _Candidate(_X):
    content: _Content = _Content()


class _Meta(_X):
    promptTokenCount: int = 0
    candidatesTokenCount: int = 0
    thoughtsTokenCount: int = 0


class _Reply(_X):
    candidates: list[_Candidate] = []
    usageMetadata: _Meta = _Meta()
    responseId: str | None = None

    def text(self) -> str:
        return "".join(
            p.text for c in self.candidates[:1] for p in c.content.parts if not p.thought
        )

    def usage(self) -> Usage:
        meta = self.usageMetadata
        return Usage(
            input_tokens=meta.promptTokenCount,
            output_tokens=meta.candidatesTokenCount + meta.thoughtsTokenCount,
        )


class GeminiProvider(HttpProvider):
    provider = "gemini"

    def _build(
        self,
        request: ModelRequest,
        *,
        json_mode: bool,
        stream: bool,
        schema: dict[str, object] | None = None,
    ) -> httpx.Request:
        config: dict[str, object] = {"maxOutputTokens": request.max_output_tokens}
        if json_mode:
            config["responseMimeType"] = "application/json"
            if schema is not None:
                # Gemini then cannot reply with extra text or fields. We still validate.
                config["responseJsonSchema"] = schema
        body: dict[str, object] = {
            "systemInstruction": {"parts": [{"text": request.system}]},
            "contents": [
                {
                    "role": "user" if m.role == "user" else "model",
                    "parts": [{"text": m.content}],
                }
                for m in request.messages
            ],
            "generationConfig": config,
        }
        base = self._base_url or BASE
        url = f"{base}/models/{self._model}:" + (
            "streamGenerateContent?alt=sse" if stream else "generateContent"
        )
        headers = {"x-goog-api-key": self._key.get_secret_value()}
        return self._json_request("POST", url, headers, body)

    def _read_reply(self, body: bytes) -> tuple[str, Usage, str | None]:
        try:
            reply = _Reply.model_validate_json(body)
        except ValidationError:
            raise InvalidModelOutput("provider reply had an unexpected shape") from None
        text = reply.text()
        if not text:
            raise InvalidModelOutput("provider returned no text")
        return text, reply.usage(), reply.responseId

    def _read_event(self, data: str) -> str:
        try:
            reply = _Reply.model_validate(json.loads(data))
        except (ValueError, ValidationError):
            raise InvalidModelOutput("stream event had an unexpected shape") from None
        usage = reply.usage()
        if usage.input_tokens or usage.output_tokens:
            self._stream_in, self._stream_out = usage.input_tokens, usage.output_tokens
        return reply.text()
