"""Planted transcripts: the evaluator agrees with the hand labels and ranks the tiers."""

from interviewloop.checks.common import answers, levels, percent, planted_unit, unfinished
from interviewloop.checks.types import Check, CheckResult, Context, Results, Unit

NAME = "planted"
CORE_MATCH_BAR = 0.90
TIERS = ("weak", "mid", "strong")


def plan(ctx: Context) -> list[Unit]:
    return [planted_unit(case) for case in ctx.cases.values()]


def _mean_level(values: dict[str, int | None]) -> float:
    assessed = [v for v in values.values() if v is not None]
    return sum(assessed) / len(assessed) if assessed else 0.0


def judge(ctx: Context, results: Results) -> CheckResult:
    units = plan(ctx)
    blocked = unfinished(NAME, units, results)
    if blocked is not None:
        return blocked
    matched = total = 0
    notes: list[str] = []
    means: dict[str, float] = {}
    for case in ctx.cases.values():
        evaluated = results.required(planted_unit(case).key)
        means[case.name] = _mean_level(levels(evaluated))
        for signal in case.rubric.signals:
            if signal.weight != "core" or signal.computed is not None:
                continue
            label = case.labels.signals[signal.id].answer
            given = answers(evaluated, signal.id)
            total += 1
            if sum(1 for a in given if a == label) >= 2:
                matched += 1
            else:
                notes.append(f"{case.name} {signal.id}: label {label}, runs {', '.join(given)}")
    kinds = sorted({c.problem_kind for c in ctx.cases.values()})
    ranked = True
    for kind in kinds:
        tiers = [means[f"{kind}-{t}"] for t in TIERS if f"{kind}-{t}" in means]
        if any(a >= b for a, b in zip(tiers, tiers[1:], strict=False)):
            ranked = False
            notes.append(f"{kind}: mean levels weak, mid, strong are {tiers}, not rising")
    rate = matched / total if total else 0.0
    numbers = [("core signals matching the labels", percent(matched, total))]
    numbers += [(f"mean level {name}", f"{value:.2f}") for name, value in means.items()]
    numbers.append(("ranking weak < mid < strong", "correct" if ranked else "wrong"))
    return CheckResult(
        name=NAME,
        passed=rate >= CORE_MATCH_BAR and ranked,
        numbers=tuple(numbers),
        notes=tuple(notes),
    )


CHECK = Check(NAME, plan, judge)
