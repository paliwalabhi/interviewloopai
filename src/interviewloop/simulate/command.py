"""``interviewloop simulate``: run the scripted candidates and write the report."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from interviewloop.checks.types import MixedRunError, Versions
from interviewloop.content_format import (
    ContentError,
    Problem,
    Role,
    find_role,
    load_pair,
    load_problem_rubrics,
    roles_dir_for,
)
from interviewloop.content_format.models import InterviewType
from interviewloop.evaluator.session_file import SessionFileError
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.models.base import Provider
from interviewloop.session import HintTiming
from interviewloop.settings import InterviewSettings
from interviewloop.simulate.runner import (
    Report,
    make_plan,
    make_replay_plan,
    problem_versions,
    render_report,
    simulate,
)
from interviewloop.simulate.scripts import ScriptError, load_scripts


class SimulationSetupError(ValueError):
    """The run cannot start. The message says why."""


def new_run_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")


async def run_simulation(
    provider: Provider,
    *,
    model: str,
    runs: int,
    run_id: str,
    out_dir: Path,
    scripts_dir: Path,
    problems_dir: Path,
    settings: InterviewSettings,
    month_spend_usd: Callable[[], float],
    max_spend_usd: float,
    say: Callable[[str], None],
    sessions: Sequence[Path] = (),
) -> Report:
    """Run, save and return the report. A run id that exists resumes: finished runs are kept.

    With ``sessions``, each file is replayed once and ``runs`` and ``scripts_dir`` are not used."""
    try:
        if sessions:
            plans = make_replay_plan(sessions, problems_dir)
            source = f"{len(plans)} session replays"
        else:
            scripts = load_scripts(scripts_dir)
            plans = make_plan(scripts, runs)
            source = f"{len(plans)} runs of {len(scripts)} scripts"
        problems: dict[str, Problem] = {}
        guards: dict[str, LeakGuard] = {}
        roles: dict[str, Role] = {}
        versions: dict[str, Versions] = {}
        for problem_id in {p.script.problem_id for p in plans}:
            folder = problems_dir / problem_id
            problems[problem_id] = load_pair(folder)[0]
            guards[problem_id] = LeakGuard.from_folder(folder)
            roles[problem_id] = find_role(roles_dir_for(problems_dir), problem_id)
            versions[problem_id] = problem_versions(
                model,
                problems[problem_id],
                roles[problem_id],
                {lv: r.version for lv, r in load_problem_rubrics(folder)[1].items()},
            )
    except (ScriptError, SessionFileError, ContentError, OSError) as exc:
        raise SimulationSetupError(str(exc)) from exc
    timings: dict[InterviewType, HintTiming] = settings.hint_timings()
    interviewers = {
        pid: ModelInterviewer(provider, {pid: guards[pid]}, timings, {pid: roles[pid]})
        for pid in problems
    }
    before = month_spend_usd()
    run_dir = out_dir / run_id
    say(f"Run {run_id}: {source}, results in {run_dir}.")
    try:
        records = await simulate(
            plans,
            problems=problems,
            guards=guards,
            versions=versions,
            interviewer_for=lambda pid: interviewers[pid],
            extractor=StatedNumberExtractor(provider),
            out_dir=run_dir,
            say=say,
            stop_now=lambda: month_spend_usd() - before >= max_spend_usd,
        )
    except (ScriptError, MixedRunError) as exc:
        raise SimulationSetupError(str(exc)) from exc
    spent = month_spend_usd() - before
    report = Report(
        run_id=run_id,
        model=model,
        records=tuple(records),
        spend_line=f"Paid spend in this pass ${spent:.4f} (limit ${max_spend_usd:.2f}).",
    )
    if len(records) < len(plans):
        raise SimulationStoppedError(report, len(plans))
    (run_dir / "report.md").write_text(render_report(report), encoding="utf-8")
    (run_dir / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return report


class SimulationStoppedError(RuntimeError):
    """The spend limit stopped the run. The finished runs are saved."""

    def __init__(self, report: Report, planned: int) -> None:
        super().__init__(f"stopped after {len(report.records)} of {planned} runs")
        self.report = report
