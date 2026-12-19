import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "ci-changes.sh"


def classify(*files: str) -> dict[str, str]:
    done = subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT), "-"],  # noqa: S607
        input="\n".join(files),
        capture_output=True,
        text=True,
        check=True,
    )
    return dict(line.split("=") for line in done.stdout.split())


ALL = {"python": "true", "web": "true", "any": "true"}
NONE = {"python": "false", "web": "false", "any": "false"}


@pytest.mark.parametrize(
    "files",
    [
        ["CHANGELOG.md"],
        ["README.md", "AGENTS.md", "CLAUDE.md"],
        ["docs/scope.md", "docs/plans/phase-2.md", "docs/interviewer.md", "docs/web.md"],
        ["LICENSE", ".github/PULL_REQUEST_TEMPLATE.md"],
        ["CHANGELOG.md", "docs/session.md"],
        [],
    ],
)
def test_changes_only_people_read_run_no_job(files: list[str]) -> None:
    assert classify(*files) == NONE


def test_the_api_page_runs_everything_because_a_test_compares_it_with_the_code() -> None:
    assert classify("docs/api.md") == ALL


def test_python_files_run_the_python_half_only() -> None:
    expected = {"python": "true", "web": "false", "any": "true"}
    for file in ("src/interviewloop/main.py", "tests/api/test_routes.py", "pyproject.toml"):
        assert classify(file) == expected
    assert classify("uv.lock", ".python-version") == expected


def test_web_files_run_the_web_half_only() -> None:
    expected = {"python": "false", "web": "true", "any": "true"}
    assert classify("web/src/App.tsx", "web/package-lock.json") == expected
    assert classify(".nvmrc") == expected


@pytest.mark.parametrize(
    "file",
    [
        "content/problems/token-budget/problem.toml",
        "tools/pyodide/run.mjs",
        "fixtures/sessions/design-mid.json",
        "scripts/task.sh",
        ".github/workflows/ci.yml",
        "check_limits.toml",
        ".env.example",
        "something-new.cfg",
    ],
)
def test_anything_else_runs_everything(file: str) -> None:
    assert classify(file) == ALL


def test_one_code_file_among_docs_runs_its_half() -> None:
    assert classify("docs/x.md", "CHANGELOG.md", "src/a.py") == {
        "python": "true",
        "web": "false",
        "any": "true",
    }
    assert classify("docs/x.md", "src/a.py", "web/a.ts") == ALL


def test_it_reads_the_difference_between_two_commits(tmp_path: Path) -> None:
    def git(*args: str) -> str:
        done = subprocess.run(  # noqa: S603
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],  # noqa: S607
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    git("init", "-q", "-b", "main")
    (tmp_path / "README.md").write_text("a\n")
    git("add", ".")
    git("commit", "-q", "-m", "one")
    base = git("rev-parse", "HEAD")
    (tmp_path / "README.md").write_text("b\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "x.md").write_text("x\n")
    git("add", ".")
    git("commit", "-q", "-m", "docs only")
    head = git("rev-parse", "HEAD")
    done = subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT), base, head],  # noqa: S607
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert dict(line.split("=") for line in done.stdout.split()) == NONE
