"""Stability: rescoring gives the same level at least 90% of the time."""

from collections import Counter

from interviewloop.checks.common import levels, percent, unfinished
from interviewloop.checks.types import Check, CheckResult, Context, Results, Unit

NAME = "stability"
REPEATS = 5
BAR = 0.90


def plan(ctx: Context) -> list[Unit]:
    return [
        Unit(NAME, case.name, "", repeat, case.events)
        for case in ctx.cases.values()
        for repeat in range(1, REPEATS + 1)
    ]


def judge(ctx: Context, results: Results) -> CheckResult:
    units = plan(ctx)
    blocked = unfinished(NAME, units, results)
    if blocked is not None:
        return blocked
    agree = total = 0
    notes: list[str] = []
    for case in ctx.cases.values():
        per_repeat = []
        for repeat in range(1, REPEATS + 1):
            evaluated = results.required(f"{NAME}/{case.name}//{repeat}")
            per_repeat.append(levels(evaluated))
        for dimension in per_repeat[0]:
            seen = [r[dimension] for r in per_repeat]
            mode, count = Counter(seen).most_common(1)[0]
            agree += count
            total += len(seen)
            if count < len(seen):
                notes.append(f"{case.name} {dimension}: levels {seen}, most common {mode}")
    return CheckResult(
        name=NAME,
        passed=total > 0 and agree / total >= BAR,
        numbers=(("repeats at the most common level", percent(agree, total)),),
        notes=tuple(notes),
    )


CHECK = Check(NAME, plan, judge)
