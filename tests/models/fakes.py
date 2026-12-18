"""Hand-written replies in each provider's real response shape, and a way to script a server."""

import json
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import SecretStr

from interviewloop.models.anthropic import AnthropicProvider
from interviewloop.models.gemini import GeminiProvider
from interviewloop.models.http import HttpProvider
from interviewloop.models.openai import OpenAIProvider
from interviewloop.models.openai_compatible import GroqProvider

PROVIDERS: dict[str, type[HttpProvider]] = {
    "gemini": GeminiProvider,
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
    "groq": GroqProvider,
}


def ok(provider: str, text: str, tokens_in: int = 11, tokens_out: int = 7) -> httpx.Response:
    if provider == "gemini":
        body: dict[str, Any] = {
            "candidates": [{"content": {"parts": [{"text": text}], "role": "model"}}],
            "usageMetadata": {"promptTokenCount": tokens_in, "candidatesTokenCount": tokens_out},
            "responseId": "req-1",
        }
    elif provider == "anthropic":
        body = {
            "id": "req-1",
            "content": [{"type": "text", "text": text}],
            "usage": {"input_tokens": tokens_in, "output_tokens": tokens_out},
        }
    else:
        body = {
            "id": "req-1",
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": tokens_in, "completion_tokens": tokens_out},
        }
    return httpx.Response(200, json=body)


def stream(
    provider: str, chunks: list[str], tokens_in: int = 11, tokens_out: int = 7
) -> httpx.Response:
    lines: list[str] = []
    if provider == "gemini":
        for i, chunk in enumerate(chunks):
            event: dict[str, Any] = {"candidates": [{"content": {"parts": [{"text": chunk}]}}]}
            if i == len(chunks) - 1:
                event["usageMetadata"] = {
                    "promptTokenCount": tokens_in,
                    "candidatesTokenCount": tokens_out,
                }
            lines.append(f"data: {json.dumps(event)}\n")
    elif provider == "anthropic":
        start = {"type": "message_start", "message": {"usage": {"input_tokens": tokens_in}}}
        lines.append(f"event: message_start\ndata: {json.dumps(start)}\n")
        for chunk in chunks:
            delta = {
                "type": "content_block_delta",
                "delta": {"type": "text_delta", "text": chunk},
            }
            lines.append(f"event: content_block_delta\ndata: {json.dumps(delta)}\n")
        end = {"type": "message_delta", "usage": {"output_tokens": tokens_out}}
        lines.append(f"event: message_delta\ndata: {json.dumps(end)}\n")
    else:
        for chunk in chunks:
            lines.append(f"data: {json.dumps({'choices': [{'delta': {'content': chunk}}]})}\n")
        usage = {
            "choices": [],
            "usage": {"prompt_tokens": tokens_in, "completion_tokens": tokens_out},
        }
        lines.append(f"data: {json.dumps(usage)}\n")
        lines.append("data: [DONE]\n")
    return httpx.Response(
        200, content="\n".join(lines).encode(), headers={"content-type": "text/event-stream"}
    )


class Script:
    """Replies in order. Records every request it receives."""

    def __init__(self, *replies: httpx.Response | Exception) -> None:
        self._replies = list(replies)
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


def make(
    provider: str, script: Script, *, key: str = "sk-test-SECRET", model: str = "test-model"
) -> HttpProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(script.handler))
    return PROVIDERS[provider](model, SecretStr(key), client, sleep=script.sleep)


Build = Callable[[str, Script], HttpProvider]
