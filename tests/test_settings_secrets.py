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
