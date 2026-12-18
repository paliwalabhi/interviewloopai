"""Live check: ``python -m interviewloop.models.live <provider:model> [--no-fallback]``.

Makes one JSON call and one streamed call against the real provider, using keys from ``.env``.
"""

import asyncio
import sys
import time

from pydantic import BaseModel

from interviewloop.models.base import ChatMessage, ModelRequest, ProviderError
from interviewloop.models.chain import GuardedProvider
from interviewloop.models.factory import build_adapter, new_client, new_guard
from interviewloop.settings import Settings


class Colours(BaseModel):
    colours: list[str]


async def _run(spec: str) -> int:
    settings = Settings()
    guard = new_guard(settings)
    async with new_client() as client:
        provider = GuardedProvider(build_adapter(spec, settings, client), guard)
        effort = "low" if spec.startswith("anthropic:") else None
        json_request = ModelRequest(
            system="You answer in JSON.",
            messages=[ChatMessage(role="user", content="List three colours.")],
            max_output_tokens=200,
            effort=effort,
        )
        started = time.perf_counter()
        completion = await provider.complete_json(json_request, Colours)
        seconds = time.perf_counter() - started
        sys.stdout.write(f"json: {completion.value.model_dump_json()}\n")
        sys.stdout.write(
            f"tokens: in {completion.usage.input_tokens}, out {completion.usage.output_tokens}; "
            f"{seconds:.1f}s\n"
        )
        text_request = json_request.model_copy(
            update={
                "system": "You answer in plain text.",
                "messages": [ChatMessage(role="user", content="Say hello in one sentence.")],
            }
        )
        chunks: list[str] = []
        async for chunk in provider.stream_text(text_request):
            chunks.append(chunk)
        sys.stdout.write(f"stream: {len(chunks)} chunks: {''.join(chunks).strip()}\n")
    sys.stdout.write(f"spend this month: ${guard.month_total_usd():.6f}\n")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.stdout.write("usage: python -m interviewloop.models.live <provider:model>\n")
        return 2
    try:
        return asyncio.run(_run(argv[0]))
    except ProviderError as exc:
        sys.stdout.write(f"failed: {type(exc).__name__}: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
