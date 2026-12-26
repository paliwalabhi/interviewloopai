"""The same cases run against every adapter."""

import json
import logging

import httpx
import pytest
from fakes import PROVIDERS, Script, make, ok, stream
from pydantic import BaseModel, Field

from interviewloop.models.base import (
    ChatMessage,
    InvalidModelOutput,
    ModelRequest,
    ProviderAuthError,
    ProviderRateLimited,
    ProviderServerError,
    ProviderTimeout,
    Usage,
)

pytestmark = pytest.mark.anyio

NAMES = sorted(PROVIDERS)


class Colours(BaseModel):
    colours: list[str]


def request(prompt: str = "List three colours.") -> ModelRequest:
    return ModelRequest(
        system="You answer in JSON.",
        messages=[ChatMessage(role="user", content=prompt)],
        max_output_tokens=100,
    )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.parametrize("name", NAMES)
async def test_json_success(name: str) -> None:
    script = Script(ok(name, '{"colours": ["red", "green", "blue"]}', 21, 9))
    done = await make(name, script).complete_json(request(), Colours)
    assert done.value.colours == ["red", "green", "blue"]
    assert (done.usage.input_tokens, done.usage.output_tokens) == (21, 9)
    assert done.request_id == "req-1"


@pytest.mark.parametrize("name", NAMES)
async def test_json_inside_a_code_fence(name: str) -> None:
    script = Script(ok(name, '```json\n{"colours": ["red"]}\n```'))
    done = await make(name, script).complete_json(request(), Colours)
    assert done.value.colours == ["red"]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("text", ["not json at all", '{"colours": "red"}', '{"hues": []}'])
async def test_bad_json_is_invalid_output_without_the_text(name: str, text: str) -> None:
    script = Script(ok(name, text))
    with pytest.raises(InvalidModelOutput) as caught:
        await make(name, script).complete_json(request(), Colours)
    assert text not in str(caught.value) + " ".join(caught.value.errors)
    assert len(script.requests) == 1


@pytest.mark.parametrize("name", NAMES)
async def test_stream_joins_in_order_and_reports_usage(name: str) -> None:
    script = Script(stream(name, ["Hel", "lo ", "there"], 30, 4))
    provider = make(name, script)
    counts: list[Usage] = []
    got = [chunk async for chunk in provider.stream_text(request(), on_usage=counts.append)]
    assert "".join(got) == "Hello there"
    assert counts == [Usage(input_tokens=30, output_tokens=4)]


@pytest.mark.parametrize("name", NAMES)
async def test_two_streams_on_one_provider_report_their_own_usage(name: str) -> None:
    script = Script(stream(name, ["a", "b"], 1000, 50), stream(name, ["c", "d"], 7, 3))
    provider = make(name, script)
    first: list[Usage] = []
    second: list[Usage] = []
    one = provider.stream_text(request(), on_usage=first.append)
    two = provider.stream_text(request(), on_usage=second.append)
    assert [await anext(one), await anext(two)] == ["a", "c"]
    assert [chunk async for chunk in one] == ["b"]
    assert [chunk async for chunk in two] == ["d"]
    assert first == [Usage(input_tokens=1000, output_tokens=50)]
    assert second == [Usage(input_tokens=7, output_tokens=3)]


@pytest.mark.parametrize("name", NAMES)
async def test_rate_limit_then_success_waits_retry_after(name: str) -> None:
    script = Script(
        httpx.Response(429, headers={"retry-after": "7"}), ok(name, '{"colours": ["a"]}')
    )
    done = await make(name, script).complete_json(request(), Colours)
    assert done.value.colours == ["a"]
    assert script.sleeps == [7.0]


@pytest.mark.parametrize("name", NAMES)
async def test_rate_limit_three_times_raises_after_three_attempts(name: str) -> None:
    script = Script(*[httpx.Response(429) for _ in range(3)])
    with pytest.raises(ProviderRateLimited):
        await make(name, script).complete_json(request(), Colours)
    assert len(script.requests) == 3
    assert len(script.sleeps) == 2


@pytest.mark.parametrize("name", NAMES)
async def test_a_long_retry_after_is_not_waited_out(name: str) -> None:
    script = Script(httpx.Response(429, headers={"retry-after": "3600"}))
    with pytest.raises(ProviderRateLimited) as caught:
        await make(name, script).complete_json(request(), Colours)
    assert caught.value.retry_after == 3600
    assert len(script.requests) == 1
    assert script.sleeps == []


@pytest.mark.parametrize("name", NAMES)
async def test_server_error_is_retried_then_raised(name: str) -> None:
    script = Script(*[httpx.Response(500) for _ in range(3)])
    with pytest.raises(ProviderServerError):
        await make(name, script).complete_json(request(), Colours)
    assert len(script.requests) == 3


@pytest.mark.parametrize("name", NAMES)
async def test_timeout_is_retried_then_raised(name: str) -> None:
    script = Script(*[httpx.ReadTimeout("slow") for _ in range(3)])
    with pytest.raises(ProviderTimeout):
        await make(name, script).complete_json(request(), Colours)
    assert len(script.requests) == 3


@pytest.mark.parametrize("name", NAMES)
async def test_auth_error_is_not_retried(name: str) -> None:
    script = Script(httpx.Response(401))
    with pytest.raises(ProviderAuthError):
        await make(name, script).complete_json(request(), Colours)
    assert len(script.requests) == 1


@pytest.mark.parametrize("name", NAMES)
async def test_key_and_prompt_never_leak(name: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    script = Script(*[httpx.Response(500) for _ in range(3)])
    with pytest.raises(ProviderServerError) as caught:
        await make(name, script).complete_json(request("PROMPT-TEXT"), Colours)
    seen = str(caught.value) + caplog.text + " ".join(str(r.url) for r in script.requests)
    assert "sk-test-SECRET" not in seen
    assert "PROMPT-TEXT" not in seen
    assert any("sk-test-SECRET" in json.dumps(dict(r.headers)) for r in script.requests)


async def test_haiku_request_has_no_sampling_parameters() -> None:
    script = Script(ok("anthropic", '{"colours": []}'))
    effortful = request().model_copy(update={"effort": "low"})
    await make("anthropic", script, model="claude-haiku-5-5").complete_json(effortful, Colours)
    body = json.loads(script.requests[0].content)
    assert not {"temperature", "top_p", "top_k"} & body.keys()
    assert body["output_config"]["effort"] == "low"
    assert script.requests[0].headers["anthropic-version"]


async def test_gemini_key_is_a_header_not_in_the_url() -> None:
    script = Script(ok("gemini", '{"colours": []}'))
    await make("gemini", script).complete_json(request(), Colours)
    sent = script.requests[0]
    assert sent.headers["x-goog-api-key"] == "sk-test-SECRET"
    assert "sk-test-SECRET" not in str(sent.url)
    assert json.loads(sent.content)["generationConfig"]["responseMimeType"] == "application/json"


async def test_gemini_is_given_the_schema_to_enforce() -> None:
    script = Script(ok("gemini", '{"colours": []}'))
    await make("gemini", script).complete_json(request(), Colours)
    config = json.loads(script.requests[0].content)["generationConfig"]
    assert config["responseJsonSchema"] == Colours.model_json_schema()


async def test_gemini_reasoning_parts_are_not_part_of_the_answer() -> None:
    reply = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "* Constraint 1: list colours.", "thought": True},
                        {"text": '{"colours": ["red"]}'},
                    ]
                }
            }
        ]
    }
    script = Script(httpx.Response(200, json=reply))
    result = await make("gemini", script).complete_json(request(), Colours)
    assert result.value.colours == ["red"]


@pytest.mark.parametrize("provider", sorted(PROVIDERS))
async def test_text_after_the_json_is_ignored(provider: str) -> None:
    script = Script(ok(provider, '{"colours": ["red"]} and some more words'))
    result = await make(provider, script).complete_json(request(), Colours)
    assert result.value.colours == ["red"]


async def test_anthropic_is_given_the_schema_without_unsupported_keywords() -> None:
    class Bounded(BaseModel):
        count: int = Field(ge=0, le=9)
        names: list[str] = Field(min_length=1)

    script = Script(ok("anthropic", '{"count": 1, "names": ["a"]}'))
    await make("anthropic", script).complete_json(request(), Bounded)
    sent = json.loads(script.requests[0].content)["output_config"]["format"]
    assert sent["type"] == "json_schema"
    text = json.dumps(sent["schema"])
    assert not any(k in text for k in ("minimum", "maximum", "minItems", "minLength"))
    assert '"count"' in text and '"names"' in text


async def test_anthropic_objects_say_they_take_no_other_properties() -> None:
    class Inner(BaseModel):
        name: str

    class Outer(BaseModel):
        items: list[Inner]

    script = Script(ok("anthropic", '{"items": []}'))
    await make("anthropic", script).complete_json(request(), Outer)
    schema = json.loads(script.requests[0].content)["output_config"]["format"]["schema"]
    assert schema["additionalProperties"] is False
    assert schema["$defs"]["Inner"]["additionalProperties"] is False
