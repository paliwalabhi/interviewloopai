"""The live scripts reach a model only through the project's own interface."""

import ast
from pathlib import Path

ROOT = Path(__file__).parents[2]
SDKS = {"anthropic", "openai", "google", "groq"}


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
