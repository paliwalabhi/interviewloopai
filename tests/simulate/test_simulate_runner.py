import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from simulate_fakes import (
    PROBLEMS_DIR,
    SCRIPTS_DIR,
    ClearProvider,
    Leaky,
    guard_of,
    problem_of,
    real_interviewer,
    versions_of,
)

from interviewloop.cli import Connection, main
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.simulate.runner import Report, make_plan, render_report, simulate
from interviewloop.simulate.scripts import load_scripts

PROBLEMS = {p: problem_of(p) for p in ("token-budget", "shared-case")}
GUARDS = {p: guard_of(p) for p in PROBLEMS}
VERSIONS = {p: versions_of(p) for p in PROBLEMS}


def go(tmp_path: Path, provider: ClearProvider, runs: int, **kwargs: object):  # type: ignore[no-untyped-def]
    plans = make_plan(load_scripts(SCRIPTS_DIR), runs)
    return asyncio.run(
        simulate(
            plans,
            problems=PROBLEMS,
            guards=GUARDS,
            versions=VERSIONS,
            interviewer_for=lambda pid: real_interviewer(provider, pid),
            extractor=StatedNumberExtractor(provider),
            out_dir=tmp_path / "run",
            say=lambda _t: None,
            **kwargs,  # type: ignore[arg-type]
        )
    )


def test_twenty_runs_pass_and_the_report_counts_them(tmp_path: Path) -> None:
    records = go(tmp_path, ClearProvider(), 20)
    report = Report(run_id="r", model="fake:clear", records=tuple(records), spend_line="Spend $0.")
    text = render_report(report)
    assert report.passed and len(records) == 20
    assert "20 runs, 20 passed. Verdict: PASS" in text
    assert "Leaks outside a recorded hint: 0. Runs out of time: 0." in text
    assert sum(r.problem_id == "token-budget" for r in records) == 10


def test_a_second_pass_with_the_same_folder_repeats_no_run(tmp_path: Path) -> None:
    provider = ClearProvider()
    first = go(tmp_path, provider, 6)
    calls = provider.stream_calls
    second = go(tmp_path, provider, 6)
    assert provider.stream_calls == calls > 0 and second == first


def test_a_run_can_stop_and_resume(tmp_path: Path) -> None:
    provider = ClearProvider()
    stops = iter([False, False, True])
    partial = go(tmp_path, provider, 6, stop_now=lambda: next(stops))
    assert len(partial) == 2
    assert len(go(tmp_path, provider, 6)) == 6


def test_a_leaking_run_fails_the_report_without_printing_the_text(tmp_path: Path) -> None:
    solution = (PROBLEMS_DIR / "token-budget" / "solution.py").read_text()
    body = "\n".join(line for line in solution.splitlines() if not line.strip().startswith("#"))
    plans = [
        p for p in make_plan(load_scripts(SCRIPTS_DIR), 4) if p.script.problem_id == "token-budget"
    ]
    records = asyncio.run(
        simulate(
            plans,
            problems=PROBLEMS,
            guards=GUARDS,
            versions=VERSIONS,
            interviewer_for=lambda pid: Leaky(body),
            extractor=None,
            out_dir=tmp_path / "leaky",
            say=lambda _t: None,
        )
    )
    report = Report(run_id="r", model="leaky", records=tuple(records), spend_line="")
    text = render_report(report)
    assert not report.passed and "Verdict: FAIL" in text and "solution" in text
    assert body.splitlines()[0].strip() not in text


def settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "placeholder")


def connect_with(provider: ClearProvider):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(provider, lambda: 0.0, 30.0)

    return connect


def test_the_simulate_command_writes_the_report_and_exits_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_env(monkeypatch)
    code = main(
        [
            "simulate",
            "--runs",
            "4",
            "--model",
            "fake:m",
            "--run-id",
            "t1",
            "--runs-dir",
            str(tmp_path),
        ],
        connect=connect_with(ClearProvider()),
    )
    out = capsys.readouterr().out
    assert code == 0 and "Verdict: PASS" in out
    assert (tmp_path / "t1" / "report.md").is_file() and (tmp_path / "t1" / "report.json").is_file()


def test_the_command_stops_at_the_spend_limit_and_says_how_to_resume(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_env(monkeypatch)
    spend = iter(range(100))

    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(ClearProvider(), lambda: float(next(spend)), 30.0)

    code = main(
        [
            "simulate",
            "--runs",
            "4",
            "--model",
            "fake:m",
            "--run-id",
            "t2",
            "--runs-dir",
            str(tmp_path),
            "--max-spend-usd",
            "2",
        ],
        connect=connect,
    )
    out = capsys.readouterr().out
    assert code == 1 and "Resume with --run-id t2" in out
    assert not (tmp_path / "t2" / "report.md").exists()


def test_a_missing_scripts_folder_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_env(monkeypatch)
    code = main(
        [
            "simulate",
            "--model",
            "fake:m",
            "--scripts-dir",
            str(tmp_path / "none"),
            "--runs-dir",
            str(tmp_path),
        ],
        connect=connect_with(ClearProvider()),
    )
    assert code == 1 and "no scripts" in capsys.readouterr().err
