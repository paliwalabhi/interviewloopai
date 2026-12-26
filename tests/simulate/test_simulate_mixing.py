"""A run id resumes only with the model, prompts and rubric versions its runs came from."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from simulate_fakes import ROOT, SCRIPTS_DIR, ClearProvider
from test_simulate_runner import connect_with, settings_env

from interviewloop.cli import main


class Bench:
    """Two finished simulated runs on content a test may edit."""

    def __init__(self, folder: Path) -> None:
        self.content = folder / "content"
        self.runs = folder / "runs"
        self.run = self.runs / "s1"
        self.scripts = SCRIPTS_DIR
        shutil.copytree(ROOT / "content", self.content)
        assert self.simulate(ClearProvider()) == 0
        (self.run / "report.md").write_text("the first report", encoding="utf-8")

    def simulate(self, provider: ClearProvider, model: str = "fake:one", runs: int = 2) -> int:
        argv = ["simulate", "--model", model, "--runs", str(runs), "--run-id", "s1"]
        argv += ["--scripts-dir", str(self.scripts), "--runs-dir", str(self.runs)]
        argv += ["--problems-dir", str(self.content / "problems")]
        return main(argv, connect=connect_with(provider))

    def refused(self, capsys: pytest.CaptureFixture[str], model: str = "fake:one") -> str:
        """Resume with the first run missing, so a check made too late would call the model."""
        (self.run / "run-01.json").unlink()
        capsys.readouterr()
        provider = ClearProvider()
        code = self.simulate(provider, model)
        err = capsys.readouterr().err
        assert code == 1
        assert provider.stream_calls == provider.json_calls == 0
        assert "s1 cannot be resumed" in err and "--run-id" in err
        assert (self.run / "report.md").read_text(encoding="utf-8") == "the first report"
        return err


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    settings_env(monkeypatch)
    return Bench(tmp_path)


def test_another_model_is_refused_and_both_are_named(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    err = bench.refused(capsys, "fake:two")
    assert "fake:one" in err and "fake:two" in err


@pytest.mark.parametrize(
    "prompt",
    [
        "interviewer.prompt._RULES",
        "interviewer.prompt.STAGE_SYSTEM",
        "interviewer.prompt.HINT_DECISION_SYSTEM",
        "interviewer.prompt.HINT_ANSWER_SYSTEM",
        "interviewer.prompt.RETRY_NOTE",
        "interviewer.prompt.ECHO_NOTE",
        "interviewer.numbers.SYSTEM_PROMPT",
    ],
)
def test_another_prompt_is_refused(
    bench: Bench,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    prompt: str,
) -> None:
    monkeypatch.setattr(f"interviewloop.{prompt}", "Be brief.")
    err = bench.refused(capsys)
    assert "prompt" in err and "rubric version" not in err


def test_another_rubric_version_is_refused(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    for path in (bench.content / "problems").glob("*/rubric*.toml"):
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace('version = "', 'version = "9', 1), encoding="utf-8")
    err = bench.refused(capsys)
    assert "rubric version" in err and "prompt" not in err


def test_a_run_saved_before_versions_were_recorded_is_refused(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    path = bench.run / "run-02.json"
    row = json.loads(path.read_text(encoding="utf-8"))
    row.pop("versions", None)
    path.write_text(json.dumps(row), encoding="utf-8")
    assert "did not record" in bench.refused(capsys)


def copy_scripts(folder: Path) -> Path:
    """The scripts and the sessions they replay, somewhere else."""
    for part in ("scripts", "sessions"):
        shutil.copytree(ROOT / "fixtures" / part, folder / part)
    return folder / "scripts"


@pytest.mark.parametrize(
    "change",
    [
        lambda script: {"id": f"other-{script['id']}"},
        lambda _script: {"expect": {"hint_given": False}},
    ],
    ids=["other scripts", "the same names with other content"],
)
def test_another_scripts_folder_is_refused(
    bench: Bench,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    change: Callable[[dict[str, Any]], dict[str, Any]],
) -> None:
    bench.scripts = copy_scripts(tmp_path / "other")
    for path in bench.scripts.glob("*.json"):
        script = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(script | change(script)), encoding="utf-8")
    bench.refused(capsys)


def test_an_edited_replayed_session_is_refused(
    bench: Bench, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    bench.scripts = copy_scripts(tmp_path / "other")
    for path in (tmp_path / "other" / "sessions").glob("*.json"):
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace('"text": "', '"text": "Well, '), encoding="utf-8")
    assert "script" in bench.refused(capsys)


def test_a_copy_of_the_scripts_folder_resumes(bench: Bench, tmp_path: Path) -> None:
    bench.scripts = copy_scripts(tmp_path / "other")
    provider = ClearProvider()
    assert bench.simulate(provider) == 0
    assert provider.stream_calls == 0


def test_a_run_saved_before_its_script_was_recorded_is_refused(
    bench: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    path = bench.run / "run-02.json"
    row = json.loads(path.read_text(encoding="utf-8"))
    row.pop("script_hash", None)
    path.write_text(json.dumps(row), encoding="utf-8")
    assert "did not record the script" in bench.refused(capsys)


def test_more_runs_can_join_a_run(bench: Bench) -> None:
    provider = ClearProvider()
    assert bench.simulate(provider, runs=4) == 0
    assert provider.stream_calls > 0


def test_the_report_gains_no_field(bench: Bench) -> None:
    report = json.loads((bench.run / "report.json").read_text(encoding="utf-8"))
    assert all(not {"versions", "script_hash"} & set(record) for record in report["records"])
