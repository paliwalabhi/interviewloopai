from pathlib import Path

import pytest
from pydantic import ValidationError

from interviewloop.models.base import MissingKeyError, parse_spec
from interviewloop.settings import Settings

ENV_VARS = [
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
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
