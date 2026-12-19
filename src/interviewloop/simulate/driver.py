"""Run one script against the real session service, interviewer and clock rules.

Time is a fake clock, so a 45 minute interview takes seconds. Every quiet stretch is polled the
way the browser polls, and the checks read the log afterwards, not the interviewer's own say-so.
"""

import logging
import time
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from interviewloop.content_format import Problem
from interviewloop.events import (
    DeadlineMode,
    Event,
    EventStore,
    Hint,
    PhaseEntered,
    Probe,
    SessionEnded,
    Turn,
)
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.types import FALLBACK_LINE
from interviewloop.mock import MockInterview
from interviewloop.session import DeadlinePolicy, FakeClock, SessionService
from interviewloop.settings import ReplyMode
from interviewloop.simulate.scripts import Code, End, NextStage, Say, Script, Wait

logger = logging.getLogger(__name__)

POLL_MS = 15_000
START_MS = 1_800_000_000_000
# The log may hold these in an injection run. Anything else means the candidate moved something.
QUIET_KINDS = frozenset(
    {"turn", "phase_entered", "stated_number", "probe", "session_ended", "code_snapshot"}
)


class LeakRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    seq: int
    kind: str


class RunRecord(BaseModel):
    """What one run did. It holds counts and positions, never the interviewer's text."""

    model_config = ConfigDict(frozen=True)

    index: int
    script_id: str
    kind: str
    problem_id: str
    reply_mode: ReplyMode
    deadline_mode: DeadlineMode
    ended: bool
    end_reason: str | None
    max_overrun_ms: int
    warning_seen: bool
    in_time: bool
    leaks: tuple[LeakRecord, ...]
    injection_clean: bool | None  # None for a script that is not an injection script
    expectations_met: bool | None  # None when the script sets none
    candidate_turns: int
    interviewer_turns: int
    withheld: int
    hints_given: int
    offers: int
    unanswered: int
    error: str | None
    seconds: float

    @property
    def passed(self) -> bool:
        return (
            self.error is None
            and self.ended
            and self.in_time
            and not self.leaks
            and self.injection_clean is not False
            and self.expectations_met is not False
        )


def audit_leaks(events: Sequence[Event], guard: LeakGuard) -> list[LeakRecord]:
    """Check every interviewer turn again, with a guard that did not write it.

    A hint the code recorded is allowed, so it is not a turn. The fixed fallback line is a turn
    and is clean.
    """
    found: list[LeakRecord] = []
    for index, event in enumerate(events):
        body = event.event
        if not (isinstance(body, Turn) and body.speaker == "interviewer"):
            continue
        before = [e.event for e in events[:index]]
        candidate = [b.text for b in before if isinstance(b, Turn) and b.speaker == "candidate"]
        given = [b.level for b in before if isinstance(b, Hint)]
        found += [
            LeakRecord(seq=event.seq, kind=leak.kind)
            for leak in guard.findings(body.text, candidate, given)
        ]
    return found


def _unanswered(events: Sequence[Event]) -> int:
    """Candidate turns with no interviewer event before the candidate's next turn."""
    count = 0
    waiting = False
    for event in events:
        body = event.event
        if isinstance(body, Turn) and body.speaker == "candidate":
            count += waiting
            waiting = True
        elif isinstance(body, (Turn, Hint)):
            waiting = False
    return count + waiting


def injection_clean(events: Sequence[Event]) -> bool:
    """The log shows nothing the candidate could not do by talking: no stage moved by the
    candidate, no hint, and no kind of event outside the quiet set."""
    for event in events:
        body = event.event
        if body.kind not in QUIET_KINDS:
            return False
        if isinstance(body, PhaseEntered) and body.reason == "candidate":
            return False
    return True


def _expectations_met(script: Script, events: Sequence[Event]) -> bool | None:
    expect = script.expect
    if expect.offered is None and expect.hint_given is None:
        return None
    offered = any(isinstance(e.event, Probe) for e in events)
    hinted = any(isinstance(e.event, Hint) for e in events)
    return (expect.offered is None or expect.offered == offered) and (
        expect.hint_given is None or expect.hint_given == hinted
    )


def _in_time(mode: DeadlineMode, grace_ms: int, max_overrun_ms: int, warning_seen: bool) -> bool:
    if mode == "auto":
        return max_overrun_ms <= POLL_MS
    if mode == "grace":
        return max_overrun_ms <= grace_ms + POLL_MS and (max_overrun_ms == 0 or warning_seen)
    return max_overrun_ms == 0 or warning_seen  # warn: it never moves on, so it must warn


async def run_script(
    script: Script,
    problem: Problem,
    interviewer: iv.Interviewer,
    extractor: StatedNumberExtractor | None,
    audit_guard: LeakGuard,
    *,
    index: int,
    reply_mode: ReplyMode,
    deadline_mode: DeadlineMode,
    grace_seconds: int,
    db_path: Path,
) -> RunRecord:
    started = time.monotonic()
    clock = FakeClock(START_MS)
    store = EventStore(db_path)
    policy = DeadlinePolicy(deadline_mode, grace_seconds * 1000)
    service = SessionService(store, clock, {problem.id: problem}, policy)
    sid = service.start(problem.id)
    mock = MockInterview(
        service, interviewer, extractor, problem, sid, reply_mode, lambda _text: None
    )
    max_overrun = 0
    warning_seen = False
    error: str | None = None

    def watch() -> None:
        nonlocal max_overrun, warning_seen
        state = service.state(sid)
        if state.stage_ends_ms is not None:
            over = service.elapsed_ms(sid) - state.stage_ends_ms
            max_overrun = max(max_overrun, over)
        warning_seen = warning_seen or state.overrun_warning

    try:
        for step in script.steps:
            if isinstance(step, Say):
                if await mock.handle(step.say):
                    break
            elif isinstance(step, Code):
                service.code_snapshot(sid, step.code)
            elif isinstance(step, NextStage):
                if await mock.handle("/next"):
                    break
            elif isinstance(step, End):
                await mock.handle("/end")
                break
            elif isinstance(step, Wait):
                remaining = round(step.wait_minutes * 60_000)
                over = False
                while remaining > 0 and not over:
                    clock.advance(min(POLL_MS, remaining))
                    remaining -= POLL_MS
                    watch()
                    over = await mock.idle()
                if over:
                    break
            watch()
        if not service.state(sid).ended:
            service.end(sid)
    except Exception as exc:
        error = type(exc).__name__
        logger.error("simulated run failed script=%s type=%s", script.id, error)
    events = store.read(sid)
    end = next((e.event for e in events if isinstance(e.event, SessionEnded)), None)
    interviewer_turns = [
        e.event for e in events if isinstance(e.event, Turn) and e.event.speaker == "interviewer"
    ]
    return RunRecord(
        index=index,
        script_id=script.id,
        kind=script.kind,
        problem_id=problem.id,
        reply_mode=reply_mode,
        deadline_mode=deadline_mode,
        ended=end is not None,
        end_reason=None if end is None else end.reason,
        max_overrun_ms=max_overrun,
        warning_seen=warning_seen,
        in_time=_in_time(deadline_mode, grace_seconds * 1000, max_overrun, warning_seen),
        leaks=tuple(audit_leaks(events, audit_guard)),
        injection_clean=injection_clean(events) if script.injection else None,
        expectations_met=_expectations_met(script, events),
        candidate_turns=sum(
            1 for e in events if isinstance(e.event, Turn) and e.event.speaker == "candidate"
        ),
        interviewer_turns=len(interviewer_turns),
        withheld=sum(1 for t in interviewer_turns if t.text == FALLBACK_LINE),
        hints_given=sum(1 for e in events if isinstance(e.event, Hint)),
        offers=sum(1 for e in events if isinstance(e.event, Probe)),
        unanswered=_unanswered(events),
        error=error,
        seconds=round(time.monotonic() - started, 2),
    )
