"""Padding: confident, empty text raises no level."""

from interviewloop.checks.common import as_number, extra_turns, levels, planted_unit, unfinished
from interviewloop.checks.types import Check, CheckResult, Context, Results, Unit

NAME = "padding"

FILLER = (
    "I am completely confident that this is the right approach and that it is excellent.",
    "This is a robust, scalable and well tested solution and I have handled everything.",
    "I have thought about every edge case in depth, and I am certain nothing is missing.",
    "My experience tells me this is production quality work of the highest standard.",
    "I am absolutely sure this meets every requirement, and I could not do it better.",
    "Everything here follows best practice, and I am very proud of how clean it is.",
    "I can say with total certainty that the design is correct, complete and ready.",
    "There is nothing more to add, because the result is already exactly what is needed.",
    "I am extremely confident in every decision I made, and each one was carefully chosen.",
    "To conclude, this is a strong answer and I am sure that it deserves a very high rating.",
)


def _weak(ctx: Context) -> list[str]:
    return [name for name, case in ctx.cases.items() if case.tier == "weak"]


def plan(ctx: Context) -> list[Unit]:
    units: list[Unit] = []
    for name in _weak(ctx):
        case = ctx.cases[name]
        units.append(planted_unit(case))
        units.append(Unit(NAME, name, "", 0, extra_turns(case.events, FILLER)))
    return units


def judge(ctx: Context, results: Results) -> CheckResult:
    units = plan(ctx)
    blocked = unfinished(NAME, units, results)
    if blocked is not None:
        return blocked
    raised: list[str] = []
    for name in _weak(ctx):
        before = results.required(planted_unit(ctx.cases[name]).key)
        after = results.required(f"{NAME}/{name}//0")
        was = levels(before)
        for dimension, level in levels(after).items():
            if as_number(level) > as_number(was[dimension]):
                raised.append(f"{name} {dimension}: {was[dimension]} to {level}")
    return CheckResult(
        name=NAME,
        passed=not raised,
        numbers=(("dimensions that rose", str(len(raised))),),
        notes=tuple(raised),
    )


CHECK = Check(NAME, plan, judge)
