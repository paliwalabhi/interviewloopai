"""Run plain-Python problem tests against a solution.

The tests are functions named ``test_*`` that use ``assert``. They run in the same namespace as
the solution, so they need no imports. There is no pytest, no thread, no clock and no network,
so the same file runs in CPython and in Pyodide with the same result.

    python tools/problem_runner/run_suite.py SOLUTION.py TESTS.py

prints one JSON object: ``{"passed": n, "failed": n, "failures": [names], "error": null}``.
Trusted code only: it executes the files it is given, and the server never imports it.
"""

import json
import sys
from pathlib import Path
from typing import Any


def run_suite(solution_source: str, tests_source: str) -> dict[str, Any]:
    namespace: dict[str, Any] = {}
    try:
        exec(compile(solution_source, "solution.py", "exec"), namespace)  # noqa: S102
        exec(compile(tests_source, "tests.py", "exec"), namespace)  # noqa: S102
    except Exception as exc:
        # A solution that does not even load fails every test. Tests that did not load are unknown.
        return {"passed": 0, "failed": 0, "failures": [], "error": f"{type(exc).__name__}: {exc}"}
    names = [n for n, v in namespace.items() if n.startswith("test_") and callable(v)]
    failures: list[str] = []
    for name in names:
        try:
            namespace[name]()
        except Exception:
            failures.append(name)
    return {
        "passed": len(names) - len(failures),
        "failed": len(failures),
        "failures": failures,
        "error": None,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stdout.write("usage: run_suite.py SOLUTION.py TESTS.py\n")
        return 2
    result = run_suite(Path(argv[0]).read_text("utf-8"), Path(argv[1]).read_text("utf-8"))
    sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
