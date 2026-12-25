"""A settings error names what is wrong, and never repeats a key that was set."""

from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_settings import BaseSettings

from interviewloop import settings
from interviewloop.cli import main

# Short, because pydantic cuts the middle out of a long value and would hide part of a leak.
SET_KEY = "fake-key-123"


@pytest.fixture(autouse=True)
def one_key_set_and_one_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)  # no .env file here
    for name in (
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "INTERVIEWLOOP_INTERVIEWER_MODEL",
        "INTERVIEWLOOP_EVALUATOR_MODEL",
        "INTERVIEWLOOP_FALLBACK_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)
    # The default models need a Gemini key, so loading the settings fails.
    monkeypatch.setenv("ANTHROPIC_API_KEY", SET_KEY)


@pytest.mark.parametrize("command", ["serve", "simulate"])
def test_a_command_with_a_missing_key_does_not_print_the_set_one(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([command]) == 1
    printed = capsys.readouterr()
    assert "no API key is set for gemini" in printed.err  # it still says what is missing
    assert SET_KEY not in printed.out + printed.err
    assert "input_value" not in printed.err


def test_the_settings_error_itself_does_not_hold_the_set_key() -> None:
    with pytest.raises(ValidationError) as raised:
        settings.Settings()
    assert SET_KEY not in str(raised.value)
    assert "input_value" not in str(raised.value)


def test_every_settings_class_keeps_input_out_of_its_errors() -> None:
    classes = [
        c
        for c in vars(settings).values()
        if isinstance(c, type) and issubclass(c, BaseSettings) and c is not BaseSettings
    ]
    assert classes
    assert [c.__name__ for c in classes if not c.model_config.get("hide_input_in_errors")] == []


@pytest.mark.parametrize(
    "variable",
    [
        "INTERVIEWLOOP_INTERVIEWER_MODEL",
        "INTERVIEWLOOP_EVALUATOR_MODEL",
        "INTERVIEWLOOP_FALLBACK_MODEL",
        "INTERVIEWLOOP_SPEECH_MODEL",
        "INTERVIEWLOOP_VOICE_MODEL",
        "INTERVIEWLOOP_VOICE_INTERVIEW_MODEL",
    ],
)
def test_a_key_pasted_into_a_model_setting_is_not_printed(
    variable: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pasted = "fake-pasted-456"
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-789")
    monkeypatch.setenv(variable, pasted)

    assert main(["doctor", "--offline"]) == 1

    printed = capsys.readouterr()
    assert "model spec must look like provider:model" in printed.out + printed.err
    assert pasted not in printed.out + printed.err


@pytest.mark.parametrize(
    "variable",
    [
        "INTERVIEWLOOP_INTERVIEWER_MODEL",
        "INTERVIEWLOOP_EVALUATOR_MODEL",
        "INTERVIEWLOOP_FALLBACK_MODEL",
    ],
)
def test_a_settings_error_names_the_model_setting_and_not_its_value(
    variable: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pasted = "fake-pasted-456"
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-789")
    monkeypatch.setenv(variable, pasted)

    assert main(["serve"]) == 1

    printed = capsys.readouterr()
    assert variable in printed.err
    assert pasted not in printed.out + printed.err
