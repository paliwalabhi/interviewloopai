"""A run id resumes only with the model, prompt and rubric versions its results came from."""

import json
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from oracle import Oracle

from interviewloop.checks.context import load_context
from interviewloop.cli import Connection, main

ROOT = Path(__file__).parents[2]
FREE = "gemini:gemini-3.1-flash-lite"
PAID = "anthropic:claude-haiku-5-5"


class Bench:
    """A checkout in a temporary folder, whose content a test may edit, and a counted model."""

    def __init__(self, folder: Path) -> None:
        self.runs = folder / "check-runs"
        self.units = self.runs / "r1" / "units.jsonl"
        self.report = self.runs / "r1" / "report.md"
        self.rubric = folder / "content" / "problems" / "token-budget" / "rubric.toml"
        self.limits = folder / "limits.toml"
        shutil.copytree(ROOT / "content", folder / "content")
        self.limits.write_text(
            f'[models."{FREE}"]\nrequests_per_minute = 60000\nrequests_per_day = 5000\n'
        )
        self.model = Oracle(load_context(ROOT / "fixtures", ROOT / "content" / "problems"))

    def check(self, model: str = FREE, *, only: str = "padding", fixtures: str = "fixtures") -> int:
        @asynccontextmanager
        async def connect(spec: str) -> AsyncIterator[Connection]:
            yield Connection(self.model, lambda: 0.0, 5.0)

        argv = ["check", "--model", model, "--only", only, "--run-id", "r1", "--yes-spend"]
        argv += ["--fixtures", str(ROOT / fixtures), "--runs-dir", str(self.runs)]
        return main([*argv, "--limits", str(self.limits)], connect_exact=connect)

    def edit_rubric(self, old: str, new: str) -> None:
        text = self.rubric.read_text(encoding="utf-8")
        assert old in text
        self.rubric.write_text(text.replace(old, new, 1), encoding="utf-8")


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    monkeypatch.chdir(tmp_path)
    return Bench(tmp_path)


def assert_refused(bench: Bench, capsys: pytest.CaptureFixture[str], code: int) -> str:
    """The command failed with no call, and left the run as it was."""
    err = capsys.readouterr().err
    assert code == 1
    assert bench.model.calls == 0
    assert "r1 cannot be resumed" in err and "--run-id" in err
    assert bench.report.read_text(encoding="utf-8") == "the first report"
    return err


def start(bench: Bench, capsys: pytest.CaptureFixture[str]) -> None:
    assert bench.check() == 0
    capsys.readouterr()
    bench.report.write_text("the first report", encoding="utf-8")
    bench.model.calls = 0


def test_another_model_is_refused_and_both_are_named(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    start(bench, capsys)
    err = assert_refused(bench, capsys, bench.check(PAID))
    assert FREE in err and PAID in err


def test_another_model_is_refused_for_checks_the_run_has_not_done(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    start(bench, capsys)
    assert_refused(bench, capsys, bench.check(PAID, only="stability"))


def test_another_system_prompt_is_refused(
    bench: Bench, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    start(bench, capsys)
    monkeypatch.setattr("interviewloop.evaluator.prompt.SYSTEM_PROMPT", "Answer every signal.")
    err = assert_refused(bench, capsys, bench.check())
    assert "prompt" in err and "rubric version" not in err


def test_a_reworded_question_is_refused_though_the_rubric_version_stayed(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    start(bench, capsys)
    bench.edit_rubric('question = "', 'question = "In short, ')
    assert "prompt" in assert_refused(bench, capsys, bench.check())


def test_another_rubric_version_is_refused_and_both_are_named(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    start(bench, capsys)
    bench.edit_rubric('version = "', 'version = "9')
    err = assert_refused(bench, capsys, bench.check())
    assert "rubric version" in err and '"9' in err
    assert "prompt" not in err


def test_the_same_sessions_as_spoken_are_refused(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    start(bench, capsys)
    assert_refused(bench, capsys, bench.check(fixtures="fixtures/spoken"))


def test_a_run_saved_before_versions_were_recorded_is_refused(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    start(bench, capsys)
    rows = [json.loads(line) for line in bench.units.read_text(encoding="utf-8").splitlines()]
    old = [json.dumps({"key": r["key"], "evaluation": r["evaluation"]}) for r in rows]
    bench.units.write_text("\n".join(old) + "\n", encoding="utf-8")
    assert "did not record" in assert_refused(bench, capsys, bench.check())


def test_the_sessions_of_other_fixtures_are_refused(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    start(bench, capsys)
    other = "fixtures/product-manager"
    bench.model = Oracle(load_context(ROOT / other, ROOT / "content" / "problems"))
    err = assert_refused(bench, capsys, bench.check(fixtures=other))
    assert "none of its" in err and "--fixtures" in err


def some_sessions(folder: Path, *names: str) -> str:
    """A fixtures folder with only these planted sessions, unchanged."""
    for part in ("sessions", "labels"):
        (folder / part).mkdir(parents=True)
        for name in names:
            shutil.copy(ROOT / "fixtures" / part / f"{name}.json", folder / part)
    deletable = json.loads((ROOT / "fixtures" / "deletable.json").read_text(encoding="utf-8"))
    kept = {name: deletable[name] for name in names if name in deletable}
    (folder / "deletable.json").write_text(json.dumps(kept), encoding="utf-8")
    return str(folder)


CODING = ("coding-weak", "coding-mid", "coding-strong")


def test_fixtures_that_share_some_sessions_with_the_run_still_resume(
    bench: Bench, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    start(bench, capsys)
    assert bench.check(only="injection", fixtures=some_sessions(tmp_path / "some", *CODING)) == 0
    assert bench.model.calls > 0


def test_more_sessions_can_join_a_run(
    bench: Bench, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert bench.check(fixtures=some_sessions(tmp_path / "some", *CODING)) == 0
    bench.model.calls = 0
    assert bench.check() == 0
    assert bench.model.calls > 0


def test_more_checks_can_join_a_run(bench: Bench, capsys: pytest.CaptureFixture[str]) -> None:
    start(bench, capsys)
    assert bench.check(only="injection") == 0
    assert bench.model.calls > 0
