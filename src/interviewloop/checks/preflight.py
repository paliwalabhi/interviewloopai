"""Before any call: will the run fit the quota, and what could it cost?"""

from dataclasses import dataclass

from interviewloop.checks.limits import Limit
from interviewloop.checks.runner import CALLS_PER_UNIT
from interviewloop.models.spend import PriceTable

DEFAULT_FREE_PACE_SECONDS = 4.0
# A bad-quote retry can double the calls. One call is at most this large.
WORST_CASE_FACTOR = 2
WORST_INPUT_TOKENS = 30_000
WORST_OUTPUT_TOKENS = 8_000


class PreflightError(ValueError):
    """The run must not start. The message says why."""


@dataclass(frozen=True)
class Plan:
    pending_units: int
    planned_calls: int
    pace_seconds: float
    worst_case_usd: float
    free: bool

    def describe(self) -> str:
        cost = "free" if self.free else f"worst case ${self.worst_case_usd:.2f}"
        return (
            f"{self.pending_units} units to run, {self.planned_calls} calls "
            f"(up to {self.planned_calls * WORST_CASE_FACTOR} with retries), {cost}."
        )


def make_plan(
    spec: str,
    pending_units: int,
    *,
    limit: Limit | None,
    used_today: int,
    prices: PriceTable,
    yes_spend: bool,
    calls_per_unit: int = CALLS_PER_UNIT,
    if_over_quota: str = "run fewer checks with --only",
) -> Plan:
    price = prices.get(spec)
    if price is None:
        raise PreflightError(f"{spec} is not in prices.toml, so its cost is unknown")
    planned = pending_units * calls_per_unit
    if limit is not None and planned > limit.requests_per_day - used_today:
        left = max(0, limit.requests_per_day - used_today)
        raise PreflightError(
            f"{planned} calls planned but only {left} are left today for {spec}. "
            f"Wait for tomorrow, or {if_over_quota}."
        )
    worst = 0.0
    if not price.is_free:
        per_call = (
            WORST_INPUT_TOKENS * price.input_per_million
            + WORST_OUTPUT_TOKENS * price.output_per_million
        ) / 1_000_000
        worst = planned * WORST_CASE_FACTOR * per_call
        if not yes_spend:
            raise PreflightError(
                f"{spec} is a paid model. Worst case ${worst:.2f}. Add --yes-spend to run it."
            )
    if limit is not None:
        pace = limit.pace_seconds
    else:
        pace = DEFAULT_FREE_PACE_SECONDS if price.is_free else 0.0
    return Plan(pending_units, planned, pace, worst, price.is_free)
