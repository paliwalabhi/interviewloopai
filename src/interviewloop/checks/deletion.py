"""Deletion: removing the one passage behind a signal flips that signal and no other."""

from interviewloop.checks.common import answers, majority, percent, planted_unit, unfinished
from interviewloop.checks.types import Case, Check, CheckResult, Context, Results, Unit
from interviewloop.evaluator.findings import Present
from interviewloop.events import Event, Turn

NAME = "deletion"
UNIT_BAR = 0.90
REMOVED = "[removed]"


def _evidence_seqs(case: Case, signal_id: str) -> set[int]:
    finding = case.labels.signals[signal_id]
    return {e.seq for e in finding.evidence} if isinstance(finding, Present) else set()


def _without(case: Case, seqs: set[int]) -> tuple[Event, ...]:
    out: list[Event] = []
    for item in case.events:
        body = item.event
        if item.seq in seqs and isinstance(body, Turn):
            item = Event(seq=item.seq, event=body.model_copy(update={"text": REMOVED}))
        out.append(item)
    return tuple(out)


def plan(ctx: Context) -> list[Unit]:
    units: list[Unit] = []
    for case in ctx.cases.values():
        if not case.deletable:
            continue
        units.append(planted_unit(case))
        for signal_id in case.deletable:
            events = _without(case, _evidence_seqs(case, signal_id))
            units.append(Unit(NAME, case.name, signal_id, 0, events))
    return units


def judge(ctx: Context, results: Results) -> CheckResult:
    units = plan(ctx)
    blocked = unfinished(NAME, units, results)
    if blocked is not None:
        return blocked
    passed = flipped = collateral_total = 0
    notes: list[str] = []
    count = 0
    for unit in units:
        if unit.check != NAME:
            continue
        count += 1
        case = ctx.cases[unit.session]
        after = results.required(unit.key)
        before = results.required(planted_unit(case).key)
        removed = _evidence_seqs(case, unit.variant)
        flips = sum(1 for a in answers(after, unit.variant) if a == "present") < 2
        collateral = [
            s.id
            for s in case.rubric.signals
            if s.id != unit.variant
            and not (_evidence_seqs(case, s.id) & removed)
            and majority(answers(after, s.id)) != majority(answers(before, s.id))
        ]
        flipped += flips
        collateral_total += len(collateral)
        if flips and not collateral:
            passed += 1
        else:
            what = "did not flip" if not flips else "flipped"
            notes.append(
                f"{case.name} {unit.variant}: {what}"
                + (f"; also changed {', '.join(collateral)}" if collateral else "")
            )
    return CheckResult(
        name=NAME,
        passed=count > 0 and passed / count >= UNIT_BAR,
        numbers=(
            ("removals that flipped only their signal", percent(passed, count)),
            ("removals that flipped their signal", percent(flipped, count)),
            ("other signals that changed", str(collateral_total)),
        ),
        notes=tuple(notes),
    )


CHECK = Check(NAME, plan, judge)
