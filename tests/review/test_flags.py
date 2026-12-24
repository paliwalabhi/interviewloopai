"""Which flags each mode of ``interviewloop review`` takes (``docs/cli.md``)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from interviewloop.cli import Connection, main
from interviewloop.models.base import MissingKeyError

ROOT = Path(__file__).parents[2]
PROBLEM = str(ROOT / "content/problems/pm-saying-no")
FAULTS = str(ROOT / "fixtures/review/faults-tune.toml")
GEMINI = "gemini:gemini-3.1-flash-lite"
HAIKU = "anthropic:claude-haiku-5-5"
GPT_OSS = "groq:openai/gpt-oss-120b"
NO_KEY = "no API key is set"

RULES = [PROBLEM]
CRITIC = [PROBLEM, "--critic", GEMINI]
REVISE = [PROBLEM, "--revise", "--writer", HAIKU, "--critic", GEMINI]
GENERATE = [PROBLEM, "--generate", "--writer", GEMINI, "--verifier", HAIKU, "--third", GPT_OSS]
LABEL = ["--label", str(ROOT / "fixtures"), "--verifier", GEMINI]

VALUES = {
    "--critic": [GEMINI],
    "--faults": [FAULTS],
    "--yes-spend": [],
    "--revise": [],
    "--generate": [],
    "--level": ["mid"],
    "--writer": [HAIKU],
    "--verifier": [HAIKU],
    "--third": [GPT_OSS],
    "--label": ["x"],
    "--problems-dir": ["elsewhere"],
    "--runs-dir": ["elsewhere"],
    "--limits": ["elsewhere.toml"],
}


def refused(mode: str, argv: list[str], *flags: str) -> list[object]:
    return [
        pytest.param(
            [*argv, flag, *VALUES[flag]],
            f"{mode} does not take {flag}",
            id=f"{mode}-{flag}".replace(" ", "-"),
        )
        for flag in flags
    ]


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        *refused(
            "a problem folder alone",
            RULES,
            "--yes-spend",
            "--level",
            "--writer",
            "--verifier",
            "--third",
            "--problems-dir",
            "--runs-dir",
            "--limits",
        ),
        *refused("--critic", CRITIC, "--level", "--writer", "--verifier", "--third"),
        *refused("--revise", REVISE, "--generate", "--level", "--verifier", "--third"),
        *refused("--generate", GENERATE, "--critic", "--problems-dir"),
        *refused("--label", LABEL, "--critic", "--generate", "--level", "--writer", "--third"),
        # A mode flag beside a stronger one, or beside an input the mode does not take.
        pytest.param(
            ["--revise", *LABEL[:2], "--writer", HAIKU, "--critic", GEMINI],
            "--revise does not take --label",
            id="revise-label",
        ),
        pytest.param(
            ["--faults", FAULTS, *GENERATE[1:]],
            "--generate does not take --faults",
            id="generate-faults",
        ),
        pytest.param(
            [*RULES, "--writer", HAIKU, "--limits", "elsewhere.toml", "--yes-spend"],
            "a problem folder alone does not take --yes-spend, --writer, --limits",
            id="every-flag-is-named",
        ),
    ],
)
def test_a_flag_the_mode_ignores_is_refused_before_a_model_is_connected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    message: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    connected: list[str] = []

    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        connected.append(spec)
        raise MissingKeyError(NO_KEY)
        yield  # pragma: no cover

    assert main(["review", *argv], connect_exact=connect) == 1

    assert capsys.readouterr() == ("", message + "\n")
    assert connected == []
    assert list(tmp_path.iterdir()) == []


# Every flag each mode takes, up to its first model.
SPEND = ["--yes-spend", "--runs-dir", "runs", "--limits", str(ROOT / "check_limits.toml")]
DIR = ["--problems-dir", str(ROOT / "content/problems")]
ON_FAULTS = ["--faults", FAULTS, *DIR, *SPEND]


@pytest.mark.parametrize(
    ("argv", "first_model"),
    [
        pytest.param([*CRITIC, *DIR, *SPEND], GEMINI, id="critic-folder"),
        pytest.param([*ON_FAULTS, "--critic", GEMINI], GEMINI, id="critic-faults"),
        pytest.param([*REVISE, *DIR, *SPEND], HAIKU, id="revise-folder"),
        pytest.param(
            ["--revise", "--writer", HAIKU, "--critic", GEMINI, *ON_FAULTS],
            HAIKU,
            id="revise-faults",
        ),
        pytest.param([*GENERATE, "--level", "mid", *SPEND], GEMINI, id="generate"),
        pytest.param([*LABEL, *DIR, *SPEND], GEMINI, id="label"),
    ],
)
def test_each_mode_takes_its_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    first_model: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    connected: list[str] = []

    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        connected.append(spec)
        raise MissingKeyError(NO_KEY)
        yield  # pragma: no cover

    assert main(["review", *argv], connect_exact=connect) == 1

    assert capsys.readouterr().err == NO_KEY + "\n"
    assert connected == [first_model]


@pytest.mark.parametrize(
    "flag",
    [
        ["--level", "senior"],
        ["--problems-dir", "content/problems"],
        ["--runs-dir", "check-runs"],
        ["--limits", "check_limits.toml"],
    ],
    ids=lambda flag: flag[0],
)
def test_a_flag_left_at_its_default_counts_as_not_given(
    capsys: pytest.CaptureFixture[str], flag: list[str]
) -> None:
    assert main(["review", PROBLEM, *flag]) == 0
    assert capsys.readouterr().err == ""
