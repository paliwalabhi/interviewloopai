"""Every command reports settings it cannot load as the same one line (``docs/cli.md``)."""

import os
from pathlib import Path

import pytest

from interviewloop.cli import main

ROOT = Path(__file__).parents[1]
GEMINI = "gemini:gemini-3.1-flash-lite"
GROQ = "groq:openai/gpt-oss-120b"
HAIKU = "anthropic:claude-haiku-5-5"
PROBLEM = "content/problems/token-budget"
CASE = "content/problems/pm-saying-no"
FAULTS = "fixtures/review/faults-tune.toml"

# Every command and mode that connects a model or serves. `evaluate` needs a stored session, and
# tests/test_cli.py covers it.
COMMANDS = {
    "serve": ["serve"],
    "simulate": ["simulate"],
    "simulate-sessions": ["simulate", "--sessions", "fixtures/sessions/coding-mid.json"],
    "mock": ["mock", "token-budget", "--model", GEMINI],
    "check": ["check", "--model", GEMINI],
    "critic": ["review", PROBLEM, "--critic", GEMINI],
    "critic-faults": ["review", "--faults", FAULTS, "--critic", GEMINI],
    "revise": ["review", PROBLEM, "--revise", "--writer", GEMINI, "--critic", GROQ],
    "revise-faults": [
        *["review", "--faults", FAULTS, "--revise", "--writer", GEMINI, "--critic", GROQ]
    ],
    "generate": [
        *["review", CASE, "--generate", "--writer", GEMINI, "--verifier", GROQ],
        *["--third", HAIKU, "--yes-spend"],
    ],
    "label": ["review", "--label", "fixtures/product-manager", "--verifier", GEMINI],
}


@pytest.fixture(autouse=True)
def no_keys_and_no_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith(("INTERVIEWLOOP_", "GEMINI_", "ANTHROPIC_", "OPENAI_")):
            monkeypatch.delenv(name)
    for name in ("content", "fixtures", "check_limits.toml"):
        (tmp_path / name).symlink_to(ROOT / name)
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize("argv", COMMANDS.values(), ids=COMMANDS)
def test_a_missing_key_is_one_settings_error_line(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv) == 1
    assert capsys.readouterr().err == (
        f"settings error: Value error, no API key is set for gemini (needed by model {GEMINI})\n"
    )


@pytest.mark.parametrize("argv", COMMANDS.values(), ids=COMMANDS)
def test_a_bad_value_is_one_line_that_names_the_variable(
    argv: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INTERVIEWLOOP_SPEND_CAP_USD", "-1")
    assert main(argv) == 1
    assert capsys.readouterr().err == (
        "settings error: INTERVIEWLOOP_SPEND_CAP_USD: Input should be greater than or equal to 0\n"
    )
