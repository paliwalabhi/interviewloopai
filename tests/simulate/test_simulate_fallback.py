"""Which runs the fallback model answered (row 64 of the human review)."""

import asyncio
import json
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

from simulate_fakes import (
    SCRIPTS_DIR,
    ClearProvider,
    guard_of,
    problem_of,
    real_interviewer,
    versions_of,
)

from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.models.base import Completion, ModelRequest, ProviderRateLimited, T
from interviewloop.models.chain import FallbackProvider
from interviewloop.simulate.driver import RunRecord
from interviewloop.simulate.runner import Report, make_plan, render_report, simulate
from interviewloop.simulate.scripts import load_scripts

PROBLEMS = {p: problem_of(p) for p in ("token-budget", "shared-case")}
GUARDS = {p: guard_of(p) for p in PROBLEMS}
VERSIONS = {p: versions_of(p) for p in PROBLEMS}


class Quota(ClearProvider):
    """A first model that can run out of quota."""

    out = False

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        if self.out:
            raise ProviderRateLimited(None)
        async for chunk in super().stream_text(request):
            yield chunk

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        if self.out:
            raise ProviderRateLimited(None)
        return await super().complete_json(request, schema)


def go(tmp_path: Path, primary: Quota, runs: int, out_from: int = 99) -> list[RunRecord]:
    """``runs`` runs through the real chain. The first model is out of quota from ``out_from``."""
    chain = FallbackProvider(primary, ClearProvider())

    def say(line: str) -> None:
        if line.startswith("run "):
            primary.out = int(line.split()[1].split("/")[0]) >= out_from

    return asyncio.run(
        simulate(
            make_plan(load_scripts(SCRIPTS_DIR), runs),
            problems=PROBLEMS,
            guards=GUARDS,
            versions=VERSIONS,
            interviewer_for=lambda pid: real_interviewer(chain, pid),
            extractor=StatedNumberExtractor(chain),
            out_dir=tmp_path,
            say=say,
        )
    )


def report_of(records: Sequence[RunRecord]) -> str:
    report = Report(run_id="r", model="fake:clear", records=tuple(records), spend_line="Spend $0.")
    return render_report(report)


def saved(tmp_path: Path, index: int) -> dict[str, object]:
    row: dict[str, object] = json.loads((tmp_path / f"run-{index:02d}.json").read_text("utf-8"))
    return row


def test_the_report_names_only_the_runs_the_fallback_model_answered(tmp_path: Path) -> None:
    records = go(tmp_path, Quota(), 3, out_from=2)
    assert [saved(tmp_path, i)["used_fallback"] for i in (1, 2, 3)] == [False, True, True]
    text = report_of(records)
    second, third = (f"run {r.index} {r.script_id}" for r in records[1:])
    assert f"Runs that used the fallback model: {second}, {third}.\n" in text
    assert "unknown" not in text


def test_the_report_says_when_no_run_used_the_fallback_model(tmp_path: Path) -> None:
    records = go(tmp_path, Quota(), 2)
    assert [saved(tmp_path, i)["used_fallback"] for i in (1, 2)] == [False, False]
    assert "Runs that used the fallback model: none.\n" in report_of(records)


def test_a_run_saved_before_this_loads_and_is_reported_as_unknown(tmp_path: Path) -> None:
    first = go(tmp_path, Quota(), 1)[0]
    row = saved(tmp_path, 1)
    row.pop("used_fallback", None)
    (tmp_path / "run-01.json").write_text(json.dumps(row), encoding="utf-8")

    records = go(tmp_path, Quota(), 1)

    assert records[0].used_fallback is None
    assert (
        "Runs that used the fallback model: none known. "
        f"Not recorded, so unknown: run 1 {first.script_id}.\n"
    ) in report_of(records)


def test_a_resume_keeps_what_each_saved_run_recorded(tmp_path: Path) -> None:
    go(tmp_path, Quota(), 1, out_from=1)
    records = go(tmp_path, Quota(), 2)
    assert [r.used_fallback for r in records] == [True, False]
    assert f"Runs that used the fallback model: run 1 {records[0].script_id}.\n" in report_of(
        records
    )
