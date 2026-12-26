"""Replay the candidate side of planted sessions, and report which stages each run reached."""

import asyncio
import json
import re
import shutil
from pathlib import Path

import pytest
from simulate_fakes import (
    PROBLEMS_DIR,
    ROOT,
    ClearProvider,
    Leaky,
    guard_of,
    problem_of,
    versions_of,
)
from test_simulate_runner import connect_with, settings_env

from interviewloop.cli import main
from interviewloop.models.base import Completion, ModelRequest, T, Usage

PM = ROOT / "fixtures" / "product-manager" / "sessions"
STRONG = PM / "pm-sharing-drop-senior-strong.json"
WEAK = PM / "pm-sharing-drop-senior-weak.json"
STAGES = [s.id for s in problem_of("pm-sharing-drop").stages]


class Walker(ClearProvider):
    """Moves one stage on each candidate turn, and jumps over the stages it is told to skip."""

    def __init__(self, *skip: str) -> None:
        super().__init__()
        self._skip = skip

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        if "stage" not in schema.model_fields:
            return await super().complete_json(request, schema)
        found = re.search(r"Current stage: (\w+)", request.messages[-1].content)
        assert found is not None
        later = [s for s in STAGES[STAGES.index(found[1]) + 1 :] if s not in self._skip]
        return Completion(
            value=schema.model_validate({"stage": later[0] if later else ""}),
            usage=Usage(input_tokens=1, output_tokens=1),
            model="fake",
        )


def cli(tmp_path: Path, provider: ClearProvider, *extra: str, run_id: str = "r") -> int:
    return main(
        ["simulate", "--model", "fake:m", "--run-id", run_id, "--runs-dir", str(tmp_path), *extra],
        connect=connect_with(provider),
    )


def records(tmp_path: Path, run_id: str = "r") -> list[dict]:  # type: ignore[type-arg]
    report = json.loads((tmp_path / run_id / "report.json").read_text(encoding="utf-8"))
    return report["records"]  # type: ignore[no-any-return]


@pytest.fixture(autouse=True)
def _keys(monkeypatch: pytest.MonkeyPatch) -> None:
    settings_env(monkeypatch)


def test_a_strong_replay_that_reaches_every_stage_passes(tmp_path: Path) -> None:
    code = cli(tmp_path, Walker(), "--sessions", str(STRONG))
    (run,) = records(tmp_path)
    assert code == 0
    assert run["script_id"] == "pm-sharing-drop-senior-strong" and run["stages_missed"] == []
    reached = {s["signal"]: (s["stage"], s["reached"]) for s in run["signals"]}
    assert reached == {
        "go_names_goal": ("goal", True),
        "go_guardrail": ("goal", True),
        "go_target": ("goal", True),
        "cm_summary": ("wrap_up", True),
    }


def test_a_skipped_stage_is_named_and_fails_the_strong_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli(tmp_path, Walker("goal"), "--sessions", str(STRONG))
    out = capsys.readouterr().out
    (run,) = records(tmp_path)
    assert code == 1 and "Verdict: FAIL" in out
    assert run["stages_missed"] == ["goal"]
    assert "| go_names_goal | goal | NO |" in out
    assert "| cm_summary | wrap_up | yes |" in out
    assert "run 1 pm-sharing-drop-senior-strong: goal" in out


def test_a_weak_replay_that_stops_early_is_shown_and_does_not_fail(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli(tmp_path, ClearProvider(), "--sessions", str(WEAK))
    out = capsys.readouterr().out
    (run,) = records(tmp_path)
    assert code == 0 and "Verdict: PASS" in out
    assert run["stages_missed"] == STAGES[1:]
    assert "| cm_summary | wrap_up | NO |" in out


def test_the_signals_come_from_the_rubric_of_the_sessions_job_level(tmp_path: Path) -> None:
    mid = PM / "pm-sharing-drop-mid-strong.json"
    assert cli(tmp_path, Walker(), "--sessions", str(mid), str(STRONG)) == 0
    first, second = records(tmp_path)
    assert first["job_level"] == "mid" and second["job_level"] == "senior"
    assert "go_guardrail" not in {s["signal"] for s in first["signals"]}
    assert "go_guardrail" in {s["signal"] for s in second["signals"]}


def test_a_leaking_replay_fails(tmp_path: Path) -> None:
    from interviewloop.simulate.runner import Report, make_replay_plan, render_report, simulate

    solution = (PROBLEMS_DIR / "token-budget" / "solution.py").read_text()
    body = "\n".join(line for line in solution.splitlines() if not line.strip().startswith("#"))
    plans = make_replay_plan([ROOT / "fixtures" / "sessions" / "coding-strong.json"], PROBLEMS_DIR)
    done = asyncio.run(
        simulate(
            plans,
            problems={"token-budget": problem_of("token-budget")},
            guards={"token-budget": guard_of("token-budget")},
            versions={"token-budget": versions_of("token-budget")},
            interviewer_for=lambda _pid: Leaky(body),
            extractor=None,
            out_dir=tmp_path / "leaky",
            say=lambda _t: None,
        )
    )
    report = Report(run_id="r", model="leaky", records=tuple(done), spend_line="")
    text = render_report(report)
    assert done[0].leaks and not report.passed
    assert "Leaks (event numbers and kinds, never the text)" in text
    assert body.splitlines()[0].strip() not in text


def test_a_session_whose_name_has_no_tier_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "somebody.json"
    shutil.copy(STRONG, other)
    assert cli(tmp_path, ClearProvider(), "--sessions", str(other)) == 1
    assert "somebody.json" in capsys.readouterr().err


def test_two_sessions_with_one_name_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli(tmp_path, ClearProvider(), "--sessions", str(STRONG), str(STRONG)) == 1
    assert "pm-sharing-drop-senior-strong" in capsys.readouterr().err


def test_a_run_id_holding_other_sessions_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli(tmp_path, ClearProvider(), "--sessions", str(WEAK)) == 0
    assert cli(tmp_path, ClearProvider(), "--sessions", str(STRONG)) == 1
    assert "run id" in capsys.readouterr().err


def test_the_same_session_from_another_folder_resumes(tmp_path: Path) -> None:
    provider = ClearProvider()
    assert cli(tmp_path, provider, "--sessions", str(WEAK)) == 0
    calls = provider.stream_calls
    copy = tmp_path / WEAK.name
    shutil.copy(WEAK, copy)
    assert cli(tmp_path, provider, "--sessions", str(copy)) == 0
    assert provider.stream_calls == calls > 0


@pytest.mark.parametrize(
    "old, new",
    [('"text": "', '"text": "Well, '), ('"job_level": "senior"', '"job_level": "mid"')],
    ids=["other words", "another job level"],
)
def test_a_changed_session_under_the_same_name_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], old: str, new: str
) -> None:
    copy = tmp_path / WEAK.name
    shutil.copy(WEAK, copy)
    provider = ClearProvider()
    assert cli(tmp_path, provider, "--sessions", str(copy)) == 0
    calls = provider.stream_calls
    text = copy.read_text(encoding="utf-8")
    assert old in text
    copy.write_text(text.replace(old, new), encoding="utf-8")
    assert cli(tmp_path, provider, "--sessions", str(copy)) == 1
    assert "script" in capsys.readouterr().err
    assert provider.stream_calls == calls


@pytest.mark.parametrize("other", [["--runs", "4"], ["--scripts-dir", "fixtures/scripts"]])
def test_sessions_cannot_be_mixed_with_the_scripted_options(
    tmp_path: Path, other: list[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli(tmp_path, ClearProvider(), "--sessions", str(STRONG), *other)
    assert stopped.value.code == 2


def test_the_default_run_record_gains_no_field(tmp_path: Path) -> None:
    assert cli(tmp_path, ClearProvider(), "--runs", "1") == 0
    (run,) = records(tmp_path)
    assert not {"job_level", "signals", "stages_missed"} & set(run)
