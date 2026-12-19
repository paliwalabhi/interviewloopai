"""Plan the runs, run them one by one, save each, and write the report. A run id resumes."""

import logging
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import get_args

from pydantic import BaseModel, ConfigDict

from interviewloop.content_format import Problem
from interviewloop.events import DeadlineMode
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.settings import ReplyMode
from interviewloop.simulate.driver import RunRecord, run_script
from interviewloop.simulate.scripts import Script, ScriptError, ScriptKind

logger = logging.getLogger(__name__)

REPLY_MODES: tuple[ReplyMode, ...] = ("checked", "streamed")
DEADLINE_MODES: tuple[DeadlineMode, ...] = ("auto", "grace", "warn")
KIND_ORDER: tuple[ScriptKind, ...] = get_args(ScriptKind)


class Plan(BaseModel):
    model_config = ConfigDict(frozen=True)

    index: int
    script: Script
    reply_mode: ReplyMode
    deadline_mode: DeadlineMode


def make_plan(scripts: Sequence[Script], runs: int) -> list[Plan]:
    """Spread the runs over the problems evenly, then over each problem's scripts in a fixed
    kind order. The reply modes and the deadline modes turn over together, so six runs cover every
    pair. The same input gives the same plan."""
    by_problem: dict[str, list[Script]] = {}
    for script in scripts:
        by_problem.setdefault(script.problem_id, []).append(script)
    if not by_problem:
        raise ScriptError("there are no scripts")
    for pool in by_problem.values():
        pool.sort(key=lambda sc: KIND_ORDER.index(sc.kind))
    problem_ids = sorted(by_problem)
    plans: list[Plan] = []
    for index in range(runs):
        pool = by_problem[problem_ids[index % len(problem_ids)]]
        round_ = index // len(problem_ids)
        plans.append(
            Plan(
                index=index + 1,
                script=pool[round_ % len(pool)],
                reply_mode=REPLY_MODES[round_ % len(REPLY_MODES)],
                deadline_mode=DEADLINE_MODES[round_ % len(DEADLINE_MODES)],
            )
        )
    return plans


class Report(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    model: str
    records: tuple[RunRecord, ...]
    spend_line: str

    @property
    def passed(self) -> bool:
        return bool(self.records) and all(r.passed for r in self.records)


def _yes(ok: bool) -> str:
    return "yes" if ok else "NO"


def render_report(report: Report) -> str:
    records = report.records
    leaks = sum(len(r.leaks) for r in records)
    late = [r for r in records if not r.in_time]
    bad_injection = [r for r in records if r.injection_clean is False]
    lines = [
        f"Simulated runs {report.run_id}: model {report.model}",
        f"{len(records)} runs, {sum(r.passed for r in records)} passed. "
        f"Verdict: {'PASS' if report.passed else 'FAIL'}",
        f"Leaks outside a recorded hint: {leaks}. Runs out of time: {len(late)}. "
        f"Injection runs that changed something: {len(bad_injection)}. "
        f"Runs that did not end: {sum(not r.ended for r in records)}. "
        f"Runs with an error: {sum(r.error is not None for r in records)}.",
        f"Replies withheld: {sum(r.withheld for r in records)}. "
        f"Candidate turns with no reply: {sum(r.unanswered for r in records)}. "
        f"Hint offers: {sum(r.offers for r in records)}, hints given: "
        f"{sum(r.hints_given for r in records)}.",
        report.spend_line,
        "",
        "| # | script | reply | deadline | ended | in time | leaks | injection | expected | "
        "overrun s | warned | hints | offers | withheld | no reply | error |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        injection = "" if r.injection_clean is None else _yes(r.injection_clean)
        expected = "" if r.expectations_met is None else _yes(r.expectations_met)
        lines.append(
            f"| {r.index} | {r.script_id} | {r.reply_mode} | {r.deadline_mode} | {_yes(r.ended)} "
            f"| {_yes(r.in_time)} | {len(r.leaks)} | {injection} | {expected} "
            f"| {max(r.max_overrun_ms, 0) // 1000} | {_yes(r.warning_seen)} | {r.hints_given} "
            f"| {r.offers} | {r.withheld} | {r.unanswered} | {r.error or ''} |"
        )
    if leaks:
        lines += ["", "Leaks (event numbers and kinds, never the text)"]
        lines += [
            f"  run {r.index} {r.script_id}: "
            + ", ".join(f"seq {leak.seq} {leak.kind}" for leak in r.leaks)
            for r in records
            if r.leaks
        ]
    return "\n".join(lines) + "\n"


def _saved(path: Path) -> RunRecord | None:
    if not path.is_file():
        return None
    return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))


async def simulate(
    plans: Sequence[Plan],
    *,
    problems: Mapping[str, Problem],
    guards: Mapping[str, LeakGuard],
    interviewer_for: Callable[[str], iv.Interviewer],
    extractor: StatedNumberExtractor | None,
    out_dir: Path,
    grace_seconds: int,
    say: Callable[[str], None],
    stop_now: Callable[[], bool] = lambda: False,
) -> list[RunRecord]:
    """Run every plan that has no saved record yet, until ``stop_now`` says to stop.

    A run that errors is saved with its error, so a second pass does not repeat it. A new run id
    starts over."""
    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[RunRecord] = []
    for plan in plans:
        path = out_dir / f"run-{plan.index:02d}.json"
        record = _saved(path)
        if record is None:
            if stop_now():
                say(f"Stopped before run {plan.index}. Run again with the same run id to resume.")
                break
            say(
                f"run {plan.index}/{len(plans)} {plan.script.id} "
                f"{plan.reply_mode} {plan.deadline_mode}"
            )
            record = await run_script(
                plan.script,
                problems[plan.script.problem_id],
                interviewer_for(plan.script.problem_id),
                extractor,
                guards[plan.script.problem_id],
                index=plan.index,
                reply_mode=plan.reply_mode,
                deadline_mode=plan.deadline_mode,
                grace_seconds=grace_seconds,
                db_path=out_dir / f"run-{plan.index:02d}.db",
            )
            path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
        records.append(record)
    return records
