from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from interviewloop.models.base import (
    ChatMessage,
    MissingKeyError,
    ModelRequest,
    parse_spec,
)
from interviewloop.models.factory import build_adapter
from interviewloop.settings import Settings

ENV_VARS = [
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "GROQ_API_KEY",
    "OPENAI_COMPATIBLE_BASE_URL",
    "OPENAI_COMPATIBLE_API_KEY",
    "INTERVIEWLOOP_DB_PATH",
    "INTERVIEWLOOP_SPEND_DB_PATH",
    "INTERVIEWLOOP_SPEND_CAP_USD",
    "INTERVIEWLOOP_INTERVIEWER_MODEL",
    "INTERVIEWLOOP_EVALUATOR_MODEL",
    "INTERVIEWLOOP_FALLBACK_MODEL",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def settings(**env: str) -> Settings:
    return Settings(_env_file=None, **env)  # type: ignore[arg-type]


def test_defaults_are_gemini_first_with_haiku_as_fallback() -> None:
    s = settings(GEMINI_API_KEY="g", ANTHROPIC_API_KEY="a")
    assert s.interviewer_model == "gemini:gemini-3.1-flash-lite"
    assert s.fallback_spec == "anthropic:claude-haiku-5-5"
    assert s.evaluator_model == "anthropic:claude-haiku-5-5"
    assert s.spend_cap_usd == 30


def test_missing_key_for_a_chosen_model_fails_at_startup() -> None:
    with pytest.raises(ValidationError):
        settings(GEMINI_API_KEY="g")  # the Haiku fallback has no key


def test_fallback_can_be_turned_off() -> None:
    s = settings(
        GEMINI_API_KEY="g",
        INTERVIEWLOOP_FALLBACK_MODEL="none",
        INTERVIEWLOOP_EVALUATOR_MODEL="gemini:gemini-3.1-flash-lite",
    )
    assert s.fallback_spec is None


def test_negative_cap_is_rejected() -> None:
    with pytest.raises(ValidationError):
        settings(GEMINI_API_KEY="g", ANTHROPIC_API_KEY="a", INTERVIEWLOOP_SPEND_CAP_USD="-1")


def test_keys_do_not_show_in_repr() -> None:
    s = settings(GEMINI_API_KEY="sk-SECRET", ANTHROPIC_API_KEY="sk-OTHER")
    assert "sk-SECRET" not in repr(s) and "sk-OTHER" not in repr(s)


def test_unknown_provider_is_a_clear_error() -> None:
    with pytest.raises(MissingKeyError):
        settings(GEMINI_API_KEY="g", ANTHROPIC_API_KEY="a").key_for("mystery")


def test_bad_spec() -> None:
    with pytest.raises(ValueError):
        parse_spec("no-colon")


def test_every_setting_is_in_env_example() -> None:
    example = (Path(__file__).parents[2] / ".env.example").read_text()
    for name in ENV_VARS:
        assert f"{name}=" in example, name
    aliases = {str(f.validation_alias) for f in Settings.model_fields.values()}
    assert aliases == set(ENV_VARS)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def groq_call(**env: str) -> httpx.Request:
    """The request one `groq:` call sends."""
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = 'data: {"choices": [{"delta": {"content": "hi"}}]}\n\ndata: [DONE]\n\n'
        return httpx.Response(200, text=body)

    chosen = settings(GEMINI_API_KEY="g", ANTHROPIC_API_KEY="a", **env)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        adapter = build_adapter("groq:openai/gpt-oss-120b", chosen, client)
        request = ModelRequest(
            system="s", messages=[ChatMessage(role="user", content="hi")], max_output_tokens=8
        )
        async for _ in adapter.stream_text(request):
            pass
    return seen[0]


@pytest.mark.anyio
@pytest.mark.parametrize("other", [{}, {"OPENAI_COMPATIBLE_API_KEY": "other-key"}])
async def test_a_groq_key_goes_to_groq_whatever_the_compatible_settings_say(
    other: dict[str, str],
) -> None:
    sent = await groq_call(
        GROQ_API_KEY="groq-key", OPENAI_COMPATIBLE_BASE_URL="https://other.example/v1", **other
    )
    assert sent.url.host == "api.groq.com"
    assert sent.headers["Authorization"] == "Bearer groq-key"


@pytest.mark.anyio
async def test_without_a_groq_key_the_compatible_settings_still_work() -> None:
    sent = await groq_call(
        OPENAI_COMPATIBLE_API_KEY="old-key", OPENAI_COMPATIBLE_BASE_URL="https://proxy.example/v1"
    )
    assert sent.url.host == "proxy.example"
    assert sent.headers["Authorization"] == "Bearer old-key"
