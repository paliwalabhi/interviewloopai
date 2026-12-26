"""Run plain-Python problem tests against a solution.

The tests are functions named ``test_*`` that use ``assert``. They run in a copy of the solution's
namespace, so they need no imports, and a helper they define does not replace a function of the
same name that the solution calls. There is no pytest, no thread, no clock and no network,
so the same file runs in CPython and in Pyodide with the same result. Only the tests that the
test file defines are run and counted, not a ``test_*`` function in the solution. Code that raises
``SystemExit`` did not load, or fails the test that called it.

    python tools/problem_runner/run_suite.py SOLUTION.py TESTS.py

prints one JSON object: ``{"passed": n, "failed": n, "failures": [names], "error": null}``.
Trusted code only: it executes the files it is given, and the server never imports it.

For an SQL problem the solution is a query, not Python. The tests then run with two names:
``query``, the candidate's SQL, and ``run_sql(sql)``, which runs SQL on a new in-memory DuckDB
built from the problem's ``data.sql`` and returns the rows as tuples. The result also holds a
``preview`` of the query: its columns and its first rows as text, or the error it raised.

    python tools/problem_runner/run_suite.py --sql DATA.sql QUERY.sql TESTS.py
"""

import json
import sys
from pathlib import Path
from typing import Any

PREVIEW_ROWS = 20


def _sql_runner(data_sql: str) -> Any:
    import duckdb  # only SQL problems need it, and they name it in their packages

    def run_sql(sql: str) -> list[tuple[Any, ...]]:
        con = duckdb.connect()
        try:
            if data_sql.strip():
                con.execute(data_sql)
            return [tuple(row) for row in con.execute(sql).fetchall()]
        finally:
            con.close()

    def preview(sql: str) -> dict[str, Any]:
        con = duckdb.connect()
        try:
            if data_sql.strip():
                con.execute(data_sql)
            cursor = con.execute(sql)
            columns = [d[0] for d in cursor.description or []]
            rows = cursor.fetchmany(PREVIEW_ROWS + 1)
        except Exception as exc:
            return {"columns": [], "rows": [], "truncated": False, "error": _message(exc)}
        finally:
            con.close()
        shown = [[None if v is None else str(v) for v in row] for row in rows[:PREVIEW_ROWS]]
        return {
            "columns": columns,
            "rows": shown,
            "truncated": len(rows) > PREVIEW_ROWS,
            "error": None,
        }

    return run_sql, preview


def _message(exc: Exception | SystemExit) -> str:
    return f"{type(exc).__name__}: {exc}"


def run_suite(
    solution_source: str, tests_source: str, language: str = "python", data_sql: str = ""
) -> dict[str, Any]:
    namespace: dict[str, Any] = {}
    preview: dict[str, Any] | None = None
    try:
        if language == "sql":
            run_sql, show = _sql_runner(data_sql)
            namespace.update(query=solution_source, run_sql=run_sql)
            preview = show(solution_source)
        else:
            exec(compile(solution_source, "solution.py", "exec"), namespace)  # noqa: S102
        # The solution's functions look names up in namespace, so the tests' names stay out of it.
        tests_namespace = dict(namespace)
        exec(compile(tests_source, "tests.py", "exec"), tests_namespace)  # noqa: S102
    except (Exception, SystemExit) as exc:
        # SystemExit is not an Exception, and code that exits did not load either.
        result: dict[str, Any] = {"passed": 0, "failed": 0, "failures": [], "error": _message(exc)}
        if preview is not None:
            result["preview"] = preview
        return result
    # A solution can define test_* names too, so keep only the functions the test file bound.
    tests = {
        name: value
        for name, value in tests_namespace.items()
        if name.startswith("test_") and callable(value) and namespace.get(name) is not value
    }
    failures: list[str] = []
    for name, test in tests.items():
        try:
            test()
        except (Exception, SystemExit):
            failures.append(name)
    result = {
        "passed": len(tests) - len(failures),
        "failed": len(failures),
        "failures": failures,
        "error": None,
    }
    if preview is not None:
        result["preview"] = preview
    return result


def main(argv: list[str]) -> int:
    language, data_sql = "python", ""
    if argv[:1] == ["--sql"] and len(argv) == 4:
        language, data_sql, argv = "sql", Path(argv[1]).read_text("utf-8"), argv[2:]
    if len(argv) != 2:
        sys.stdout.write("usage: run_suite.py [--sql DATA.sql] SOLUTION TESTS.py\n")
        return 2
    result = run_suite(
        Path(argv[0]).read_text("utf-8"), Path(argv[1]).read_text("utf-8"), language, data_sql
    )
    sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
