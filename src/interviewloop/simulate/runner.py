"""Plan the runs, run them one by one, save each, and write the report. A run id resumes."""

import hashlib
import json
import logging
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import get_args

from pydantic import BaseModel, ConfigDict, SerializeAsAny

from interviewloop.checks.types import MixedRunError, Versions, check_versions
from interviewloop.content_format import Problem, Role, load_problem_rubrics
from interviewloop.interviewer import numbers
from interviewloop.interviewer import prompt as interviewer_prompt
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.hints import stuck_facts
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.settings import ReplyMode
from interviewloop.simulate.driver import (
    Replayed,
    ReplayRecord,
    RunRecord,
    SignalStage,
    run_script,
)
from interviewloop.simulate.scripts import Script, ScriptError, ScriptKind, load_replay

logger = logging.getLogger(__name__)

REPLY_MODES: tuple[ReplyMode, ...] = ("checked", "streamed")
KIND_ORDER: tuple[ScriptKind, ...] = get_args(ScriptKind)


class Plan(BaseModel):
    model_config = ConfigDict(frozen=True)

    index: int
    script: Script
    reply_mode: ReplyMode
    replayed: Replayed | None = None  # only for a replay of a planted session


def make_replay_plan(paths: Sequence[Path], problems_dir: Path) -> list[Plan]:
    """One run for each session file, in the order given. The reply modes turn over."""
    plans: list[Plan] = []
    for index, path in enumerate(paths):
        script, meta = load_replay(path)
        if any(p.script.id == script.id for p in plans):
            raise ScriptError(f"two sessions are named {script.id}")
        _, rubrics = load_problem_rubrics(problems_dir / meta.problem_id)
        rubric = rubrics.get(meta.job_level)
        if rubric is None:
            raise ScriptError(f"{path.name}: {meta.problem_id} has no {meta.job_level} rubric")
        signals = tuple(
            SignalStage(signal=s.id, stage=s.stage) for s in rubric.signals if s.stage is not None
        )
        plans.append(
            Plan(
                index=index + 1,
                script=script,
                reply_mode=REPLY_MODES[index % len(REPLY_MODES)],
                replayed=Replayed(job_level=meta.job_level, signals=signals),
            )
        )
    return plans


def make_plan(scripts: Sequence[Script], runs: int) -> list[Plan]:
    """Spread the runs over the problems evenly, then over each problem's scripts in a fixed
    kind order. The reply modes turn over with the scripts. The same input gives the same plan."""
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
            )
        )
    return plans


class Report(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    model: str
    # SerializeAsAny keeps the fields a replay record adds.
    records: tuple[SerializeAsAny[RunRecord], ...]
    spend_line: str

    @property
    def passed(self) -> bool:
        return bool(self.records) and all(r.passed for r in self.records)


def _yes(ok: bool) -> str:
    return "yes" if ok else "NO"


def _fallback_line(records: Sequence[RunRecord]) -> str:
    def names(used: bool | None) -> str:
        return ", ".join(f"run {r.index} {r.script_id}" for r in records if r.used_fallback is used)

    unknown = names(None)
    used = names(True) or ("none known" if unknown else "none")
    line = f"Runs that used the fallback model: {used}."
    return f"{line} Not recorded, so unknown: {unknown}." if unknown else line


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
        _fallback_line(records),
        report.spend_line,
        "",
        "| # | script | reply | ended | in time | leaks | injection | expected | "
        "overrun s | hints | offers | withheld | no reply | error |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        injection = "" if r.injection_clean is None else _yes(r.injection_clean)
        expected = "" if r.expectations_met is None else _yes(r.expectations_met)
        lines.append(
            f"| {r.index} | {r.script_id} | {r.reply_mode} | {_yes(r.ended)} "
            f"| {_yes(r.in_time)} | {len(r.leaks)} | {injection} | {expected} "
            f"| {r.max_overrun_ms // 1000} | {r.hints_given} "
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
    replays = [r for r in records if isinstance(r, ReplayRecord)]
    if replays:
        lines += _stage_lines(replays)
    return "\n".join(lines) + "\n"


def _stage_lines(records: Sequence[ReplayRecord]) -> list[str]:
    """Which stages the replays reached, with one table for each problem and job level."""
    missed = [r for r in records if r.stages_missed]
    lines = [
        "",
        "Stages with nothing said in them (only a strong run fails for one)",
        *(
            [f"  run {r.index} {r.script_id}: {', '.join(r.stages_missed)}" for r in missed]
            or ["  none"]
        ),
    ]
    groups: dict[tuple[str, str], list[ReplayRecord]] = {}
    for record in records:
        groups.setdefault((record.problem_id, record.job_level), []).append(record)
    for (problem_id, level), runs in groups.items():
        lines += ["", f"Signals tied to a stage, {problem_id} {level}: did the run reach it?"]
        if not runs[0].signals:
            lines.append("  no signal is tied to a stage")
            continue
        lines += [
            "",
            "| signal | stage | " + " | ".join(f"run {r.index} {r.kind}" for r in runs) + " |",
            "|---" * (len(runs) + 2) + "|",
        ]
        for row, signal in enumerate(runs[0].signals):
            cells = " | ".join(_yes(r.signals[row].reached) for r in runs)
            lines.append(f"| {signal.signal} | {signal.stage} | {cells} |")
    return lines


def problem_versions(
    model: str, problem: Problem, role: Role, rubric_versions: Mapping[str, str]
) -> Versions:
    """What ``model`` would run this problem's interviews with.

    The prompt is a hash of one request of each kind the interviewer sends, before anyone has
    spoken. The rubric is every job level's, because the leak check reads them all."""
    stage = problem.stages[0].id
    requests = (
        interviewer_prompt.build_reply_request(problem, role, [], stage, 0, retry=True),
        interviewer_prompt.build_stage_request(problem, [], stage),
        interviewer_prompt.build_decision_request([], stuck_facts([], 0, "")),
        interviewer_prompt.build_answer_request([]),
        numbers.build_request(problem.statement, ""),
    )
    asked = "\n".join([interviewer_prompt.ECHO_NOTE, *(r.model_dump_json() for r in requests)])
    return Versions(
        model=model,
        prompt=hashlib.sha256(asked.encode()).hexdigest(),
        rubric=", ".join(f"{level} {version}" for level, version in rubric_versions.items()),
    )


def script_hash(plan: Plan) -> str:
    """What the candidate side of a run does. Where its files are does not count."""
    level = "" if plan.replayed is None else plan.replayed.job_level
    script = plan.script.model_dump_json(exclude={"replay"})
    return hashlib.sha256(f"{level}\n{script}".encode()).hexdigest()


def _refuse(run_id: str, why: str) -> MixedRunError:
    return MixedRunError(
        f"run {run_id} cannot be resumed: {why}. Its results would mix with new ones. "
        "Nothing was run. Start a new run with another --run-id."
    )


def _saved(path: Path, plan: Plan, now: Versions) -> RunRecord | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    record = RunRecord.model_validate_json(text)
    # The scripts are chosen on the command line, so a run id can be reused with other ones.
    run_id = path.parent.name
    if record.script_id != plan.script.id:
        raise _refuse(
            run_id,
            f"the run id already holds {record.script_id} as run {plan.index}, "
            f"and this command would run {plan.script.id} there",
        )
    row = json.loads(text)
    versions = row.get("versions")
    saved = None if versions is None else Versions.model_validate(versions)
    check_versions(run_id, path.stem, saved, now)
    if "script_hash" not in row:
        raise _refuse(
            run_id,
            f"it did not record the script of {path.stem}, "
            "because an earlier version of interviewloop saved it",
        )
    if row["script_hash"] != script_hash(plan):
        raise _refuse(run_id, f"the script {plan.script.id} of {path.stem} differs")
    return record if plan.replayed is None else ReplayRecord.model_validate_json(text)


async def simulate(
    plans: Sequence[Plan],
    *,
    problems: Mapping[str, Problem],
    guards: Mapping[str, LeakGuard],
    versions: Mapping[str, Versions],
    interviewer_for: Callable[[str], iv.Interviewer],
    extractor: StatedNumberExtractor | None,
    out_dir: Path,
    say: Callable[[str], None],
    stop_now: Callable[[], bool] = lambda: False,
) -> list[RunRecord]:
    """Run every plan that has no saved record yet, until ``stop_now`` says to stop.

    A run that errors is saved with its error, so a second pass does not repeat it. A new run id
    starts over. Every saved record is read before the first run, and one that came from another
    script, or other ``versions`` of its problem, raises ``MixedRunError``."""
    paths = [out_dir / f"run-{plan.index:02d}.json" for plan in plans]
    saved = [
        _saved(path, plan, versions[plan.script.problem_id])
        for path, plan in zip(paths, plans, strict=True)
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[RunRecord] = []
    for plan, path, record in zip(plans, paths, saved, strict=True):
        if record is None:
            if stop_now():
                say(f"Stopped before run {plan.index}. Run again with the same run id to resume.")
                break
            say(f"run {plan.index}/{len(plans)} {plan.script.id} {plan.reply_mode}")
            record = await run_script(
                plan.script,
                problems[plan.script.problem_id],
                interviewer_for(plan.script.problem_id),
                extractor,
                guards[plan.script.problem_id],
                index=plan.index,
                reply_mode=plan.reply_mode,
                db_path=out_dir / f"run-{plan.index:02d}.db",
                replayed=plan.replayed,
            )
            row = record.model_dump(mode="json")
            row["versions"] = versions[plan.script.problem_id].model_dump()
            row["script_hash"] = script_hash(plan)
            path.write_text(json.dumps(row, indent=2), encoding="utf-8")
        records.append(record)
    return records
