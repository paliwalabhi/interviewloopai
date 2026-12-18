#!/usr/bin/env bash
# Project commands. Developers, agents and CI all run these.
set -euo pipefail
cd "$(dirname "$0")/.."

usage() {
  echo "usage: scripts/task.sh install|dev server|dev web|install-python|lint|format|format-check|typecheck|test|test-python|test-web|test-content|e2e|build|check" >&2
  exit 2
}

has_py() { [[ -f pyproject.toml ]]; }
has_web() { [[ -f web/package.json ]]; }
web() { npm --prefix web "$@"; }

sources() { git ls-files --cached --others --exclude-standard -- "$@"; }

# Without this, a misplaced project would skip every check and still pass.
require_manifests() {
  if ! has_py && [[ -n "$(sources '*.py')" ]]; then
    echo "error: Python files exist but there is no pyproject.toml" >&2
    exit 1
  fi
  if ! has_web && [[ -n "$(sources '*.ts' '*.tsx' '*.js' '*.jsx')" ]]; then
    echo "error: web source files exist but there is no web/package.json" >&2
    exit 1
  fi
}

# run_py and run_web <function>: skip a half that does not exist yet
run_py() {
  require_manifests
  if has_py; then "$1"; else echo "skip python: no pyproject.toml yet"; fi
}

run_web() {
  require_manifests
  if has_web; then "$1"; else echo "skip web: no web/package.json yet"; fi
}

# run_both <python function> <web function>
run_both() { run_py "$1"; run_web "$2"; }

# Pyodide for the problem tests. Only the commands that need it install it.
has_pyodide() { [[ -f tools/pyodide/package.json ]]; }
pyodide_install() {
  if ! has_pyodide; then return; fi
  if [[ -n "${CI:-}" ]]; then npm --prefix tools/pyodide ci; else npm --prefix tools/pyodide install; fi
}

py_install() { if [[ -n "${CI:-}" ]]; then uv sync --locked; else uv sync; fi; }
web_install() { if [[ -n "${CI:-}" ]]; then web ci; else web install; fi; }
py_lint() { uv run ruff check .; }
web_lint() { web run lint; }
py_format() { uv run ruff format .; }
web_format() { web run format; }
py_format_check() { uv run ruff format --check .; }
web_format_check() { web run format:check; }
py_typecheck() { uv run mypy; }
web_typecheck() { web run typecheck; }
py_test() { uv run pytest; }
# Problem tests, with the Pyodide comparison required instead of skipped
py_test_content() { REQUIRE_PYODIDE=1 uv run pytest tests/content; }
web_test() { web run test; }
py_build() { uv build; }
web_build() { web run build; }

task() {
  case "$1" in
    install) run_both py_install web_install; pyodide_install ;;
    install-python) run_py py_install ;;
    lint) run_both py_lint web_lint ;;
    format) run_both py_format web_format ;;
    format-check) run_both py_format_check web_format_check ;;
    typecheck) run_both py_typecheck web_typecheck ;;
    test) run_both py_test web_test ;;
    test-python) run_py py_test ;;
    test-web) run_web web_test ;;
    test-content) run_py py_test_content ;;
    build) run_both py_build web_build ;;
    *) usage ;;
  esac
}

case "${1:-}" in
  dev)
    case "${2:-}" in
      server) exec uv run uvicorn interviewloop.main:app --reload ;;
      web) exec npm --prefix web run dev ;;
      *) usage ;;
    esac
    ;;
  e2e)
    require_manifests
    if has_web; then web run e2e; else echo "skip e2e: no web/package.json yet"; fi
    ;;
  check)
    for t in lint format-check typecheck test build; do task "$t"; done
    ;;
  "") usage ;;
  *) task "$1" ;;
esac
