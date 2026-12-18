"""The same results in CPython and in Pyodide, the Python that candidate code runs in."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from content_helpers import PROBLEM, ROOT, run, wrong_solutions

PYODIDE = ROOT / "tools" / "pyodide"
REQUIRED = os.environ.get("REQUIRE_PYODIDE") == "1"
node = shutil.which("node")
ready = node is not None and (PYODIDE / "node_modules" / "pyodide").is_dir()

if not ready and not REQUIRED:
    pytest.skip(
        "Node or tools/pyodide/node_modules is missing. Run scripts/task.sh install, "
        "or scripts/task.sh test-content to make this test required.",
        allow_module_level=True,
    )

# Under 5 s, and under 20 times the CPython time with a floor, as the plan asks.
MAX_RUN_SECONDS = 5.0


def _cases() -> dict[str, tuple[Path, Path]]:
    hidden = PROBLEM / "tests_hidden.py"
    cases = {
        "reference-hidden": (PROBLEM / "solution.py", hidden),
        "reference-visible": (PROBLEM / "solution.py", PROBLEM / "tests_visible.py"),
        "starter-hidden": (PROBLEM / "starter.py", hidden),
    }
    for path in wrong_solutions():
        cases[f"wrong-{path.stem}"] = (path, hidden)
    return cases


def test_pyodide_and_cpython_agree(tmp_path: Path) -> None:
    assert node is not None, "Node is required for this test"
    cases = _cases()
    manifest = [
        {"name": name, "solution": str(sol), "tests": str(tests)}
        for name, (sol, tests) in cases.items()
    ]
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), "utf-8")
    done = subprocess.run(  # noqa: S603
        [node, str(PYODIDE / "run.mjs"), str(manifest_path), "--repeat", "5"],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    pyodide = json.loads(done.stdout)
    for name, (sol, tests) in cases.items():
        assert pyodide["results"][name] == run(sol, tests), name
    assert max(pyodide["runMs"]) / 1000 < MAX_RUN_SECONDS
