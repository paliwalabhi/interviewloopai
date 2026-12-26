"""``interviewloop check`` (``docs/cli.md``)."""

import argparse
from datetime import UTC, datetime

from interviewloop.checks.context import load_context
from interviewloop.checks.limits import load_limits
from interviewloop.checks.preflight import PreflightError, make_plan
from interviewloop.checks.report import render as render_check_report
from interviewloop.checks.runner import plan_units, run_checks, select, unit_versions
from interviewloop.checks.store import DayLedger, RunStore
from interviewloop.checks.types import CheckSetupError, MixedRunError
from interviewloop.cli.common import PROBLEMS_DIR, Connect, _complain, _say, _spend_line
from interviewloop.models.base import parse_spec
from interviewloop.models.spend import PriceTable


async def _check(args: argparse.Namespace, connect_exact: Connect) -> int:
    try:
        ctx = load_context(args.fixtures, PROBLEMS_DIR)
        parse_spec(args.model)
    except (CheckSetupError, ValueError) as exc:
        _complain(str(exc))
        return 1
    if args.concurrency < 1:
        _complain("--concurrency must be at least 1")
        return 1
    checks = select(args.only)
    run_id = args.run_id or datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    store = RunStore(args.runs_dir / run_id, unit_versions(ctx, args.model))
    try:
        done = store.load()
    except MixedRunError as exc:
        _complain(str(exc))
        return 1
    pending = len([k for k in plan_units(ctx, checks) if k not in done])
    ledger = DayLedger(args.runs_dir / "calls-by-day.json")
    try:
        plan = make_plan(
            args.model,
            pending,
            limit=load_limits(args.limits).get(args.model),
            used_today=ledger.used_today(args.model),
            prices=PriceTable.load(),
            yes_spend=args.yes_spend,
        )
    except PreflightError as exc:
        _complain(str(exc))
        return 1
    _say(f"Run {run_id}. {plan.describe()}")
    async with connect_exact(args.model) as connection:
        before = connection.month_spend_usd()
        outcome = await run_checks(
            ctx,
            connection.provider,
            store,
            checks,
            pace_seconds=plan.pace_seconds,
            concurrency=args.concurrency,
        )
        after = connection.month_spend_usd()
    ledger.add(args.model, outcome.calls_made)
    spend_line = _spend_line(before, after, connection.cap_usd)
    text = render_check_report(outcome, spec=args.model, run_id=run_id, spend_line=spend_line)
    (args.runs_dir / run_id).mkdir(parents=True, exist_ok=True)
    (args.runs_dir / run_id / "report.md").write_text(text, encoding="utf-8")
    _say(text)
    ok = all(r.passed for r in outcome.results) and outcome.stopped is None
    return 0 if ok else 1
