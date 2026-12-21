"""Speech settings need no key until a spoken interview starts, and every one is in .env.example."""

from pathlib import Path

import pytest

from interviewloop.settings import SpeechSettings

ENV_VARS = {
    "GEMINI_API_KEY",
    "INTERVIEWLOOP_SPEECH_MODEL",
    "INTERVIEWLOOP_VOICE_MODEL",
    "INTERVIEWLOOP_SPEECH_PAID",
    "INTERVIEWLOOP_VOICE_INTERVIEW_MODEL",
    "INTERVIEWLOOP_VOICE_ORIGINS",
}


def test_the_defaults_are_the_gemini_models_on_the_free_tier() -> None:
    settings = SpeechSettings(_env_file=None)
    assert settings.speech_model == "gemini:gemini-transcribe-live-1"
    assert settings.voice_model == "gemini:gemini-3.8-live"
    assert settings.speech_paid is False
    assert settings.gemini_api_key is None


def test_paid_speech_is_a_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERVIEWLOOP_SPEECH_PAID", "true")
    assert SpeechSettings(_env_file=None).speech_paid is True


def test_every_speech_setting_is_in_env_example() -> None:
    example = (Path(__file__).parents[2] / ".env.example").read_text()
    aliases = {str(f.validation_alias) for f in SpeechSettings.model_fields.values()}
    assert aliases == ENV_VARS
    for name in ENV_VARS:
        assert f"{name}=" in example, name


def test_voice_origins_are_read_as_a_comma_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERVIEWLOOP_VOICE_ORIGINS", " http://localhost:5173/ ,,http://a.test")
    settings = SpeechSettings(_env_file=None)
    assert settings.voice_origins == ("http://localhost:5173", "http://a.test")
    assert settings.voice_interview_model == "anthropic:claude-haiku-5-5"
