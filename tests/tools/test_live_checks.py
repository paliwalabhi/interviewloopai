"""The live scripts reach a model only through the project's own interface."""

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SDKS = {"anthropic", "openai", "google", "groq"}
sys.path.insert(0, str(ROOT / "tools" / "live_checks"))
import budget  # noqa: E402

from interviewloop.models.base import ChatMessage, ModelRequest, SpendCapReached, Usage  # noqa: E402


def test_no_live_check_imports_a_provider_sdk() -> None:
    files = sorted((ROOT / "tools" / "live_checks").glob("*.py"))
    assert files
    for path in files:
        for node in ast.walk(ast.parse(path.read_text())):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            for name in names:
                assert name.split(".")[0] not in SDKS, f"{path.name} imports {name}"


PAID_CHECKS = [
    "candidate_audio.py",
    "evaluation_time.py",
    "listener.py",
    "long_stream.py",
    "replay.py",
    "reply_speed.py",
    "speech.py",
]


def test_every_paid_live_check_takes_max_usd_and_its_own_spend_file() -> None:
    for name in PAID_CHECKS:
        text = (ROOT / "tools" / "live_checks" / name).read_text()
        assert "budget." in text, name
    parser = budget.parser("a check")
    args = parser.parse_args(["--max-usd", "0.5"])
    assert args.max_usd == 0.5
    assert "a check" in str(args.spend_file) or args.spend_file.name.endswith(".db")


def test_max_usd_stops_the_run_before_passing_it(tmp_path: Path) -> None:
    spend = budget.run_guard(0.001, tmp_path / "check-spend.db")
    small = ModelRequest(
        system="s", messages=[ChatMessage(role="user", content="hi")], max_output_tokens=100
    )
    spend.check("anthropic:claude-haiku-5-5", small)
    spend.record("anthropic:claude-haiku-5-5", Usage(input_tokens=5000, output_tokens=1000))
    with pytest.raises(SpendCapReached):
        spend.check("anthropic:claude-haiku-5-5", small)
