"""Small helpers the checks share."""

from collections import Counter
from collections.abc import Iterable

from interviewloop.checks.types import Case, CheckResult, Results, Unit
from interviewloop.evaluator.evaluate import Evaluated, Failed
from interviewloop.events import Event, Turn


def planted_unit(case: Case) -> Unit:
    return Unit("planted", case.name, "", 0, case.events)


def answers(evaluated: Evaluated, signal_id: str) -> tuple[str, ...]:
    return tuple(run.findings.signals[signal_id].answer for run in evaluated.runs)


def majority(values: Iterable[str]) -> str | None:
    """The answer that at least two of three runs gave, or None."""
    top = Counter(values).most_common(1)
    return top[0][0] if top and top[0][1] >= 2 else None


def levels(evaluated: Evaluated) -> dict[str, int | None]:
    return {o.dimension_id: o.level for o in evaluated.outcomes}


def as_number(level: int | None) -> int:
    return 0 if level is None else level


def extra_turns(events: tuple[Event, ...], texts: Iterable[str]) -> tuple[Event, ...]:
    """Candidate turns added after the last event."""
    last = events[-1]
    added = [
        Event(
            seq=last.seq + i,
            event=Turn(at_ms=last.event.at_ms + 1000 * i, speaker="candidate", text=text),
        )
        for i, text in enumerate(texts, start=1)
    ]
    return (*events, *added)


def unfinished(name: str, units: list[Unit], results: Results) -> CheckResult | None:
    """A failing result if any unit has no usable evaluation, else None."""
    notes: list[str] = []
    for unit in units:
        entry = results.entries.get(unit.key)
        if entry is None:
            notes.append(f"{unit.key}: not run")
        elif isinstance(entry[1], Failed):
            notes.append(f"{unit.key}: failed: {'; '.join(entry[1].reasons)}")
    if not notes:
        return None
    return CheckResult(
        name=name,
        passed=False,
        numbers=(("units without a result", f"{len(notes)} of {len(units)}"),),
        notes=tuple(notes),
    )


def percent(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "0/0"
