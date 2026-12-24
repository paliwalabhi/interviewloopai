"""``interviewloop simulate`` (``docs/cli.md``)."""

import argparse

from interviewloop.cli.common import Connect, _complain, _load, _say
from interviewloop.models.base import parse_spec
from interviewloop.settings import InterviewSettings, Settings
from interviewloop.simulate.command import (
    SimulationSetupError,
    SimulationStoppedError,
    new_run_id,
    run_simulation,
)
from interviewloop.simulate.runner import render_report


async def _simulate(args: argparse.Namespace, connect: Connect) -> int:
    try:
        settings = _load(Settings)
        spec = args.model or settings.interviewer_model
        parse_spec(spec)
    except ValueError as exc:
        _complain(str(exc))
        return 1
    run_id = args.run_id or new_run_id()
    async with connect(spec) as connection:
        try:
            report = await run_simulation(
                connection.provider,
                model=spec,
                runs=20 if args.runs is None else args.runs,
                sessions=args.sessions,
                run_id=run_id,
                out_dir=args.runs_dir,
                scripts_dir=args.scripts_dir,
                problems_dir=args.problems_dir,
                settings=_load(InterviewSettings),
                month_spend_usd=connection.month_spend_usd,
                max_spend_usd=args.max_spend_usd,
                say=_say,
            )
        except SimulationSetupError as exc:
            _complain(str(exc))
            return 1
        except SimulationStoppedError as exc:
            _say(f"Spend limit reached: {exc}. Resume with --run-id {run_id}.")
            return 1
    _say(render_report(report))
    return 0 if report.passed else 1
