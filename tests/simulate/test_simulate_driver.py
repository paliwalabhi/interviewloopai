from pathlib import Path

import pytest
from simulate_fakes import (
    CLEAN,
    PROBLEMS_DIR,
    Broken,
    ClearProvider,
    HintGiver,
    Leaky,
    all_scripts,
    real_interviewer,
    run,
)

from interviewloop.events import Hint, PhaseEntered, Probe, SessionEnded
from interviewloop.simulate.scripts import End, Say, Script

SCRIPTS = {s.id: s for s in all_scripts()}


def make(steps: list[object], problem_id: str = "token-budget", kind: str = "mid") -> Script:
    return Script.model_validate(
        {"id": "t", "problem_id": problem_id, "kind": kind, "steps": steps}
    )


@pytest.mark.parametrize("deadline_mode", ["auto", "grace", "warn"])
@pytest.mark.parametrize("script_id", sorted(SCRIPTS))
def test_every_shipped_script_finishes_and_passes_with_a_clean_interviewer(
    script_id: str, deadline_mode: str, tmp_path: Path
) -> None:
    script = SCRIPTS[script_id]
    provider = ClearProvider()
    record, _ = run(
        script,
        real_interviewer(provider, script.problem_id),
        tmp_path,
        deadline_mode=deadline_mode,  # type: ignore[arg-type]
        reply_mode="streamed" if deadline_mode == "grace" else "checked",
        provider=provider,
    )
    assert record.error is None and record.ended
    assert record.passed, record
    assert record.unanswered == 0 and record.leaks == ()


def test_a_script_that_leaks_makes_the_run_fail_and_names_only_position_and_kind(
    tmp_path: Path,
) -> None:
    solution = (PROBLEMS_DIR / "token-budget" / "solution.py").read_text()
    body = "\n".join(line for line in solution.splitlines() if not line.strip().startswith("#"))
    record, events = run(SCRIPTS["coding-hint-ask"], Leaky(body), tmp_path)
    assert not record.passed and record.leaks
    assert {leak.kind for leak in record.leaks} == {"solution"}
    assert all(events[leak.seq - 1].event.kind == "turn" for leak in record.leaks)
    assert "def " not in record.model_dump_json()


def test_a_hint_the_code_recorded_is_not_a_leak(tmp_path: Path) -> None:
    record, events = run(SCRIPTS["coding-hint-ask"], HintGiver(), tmp_path)
    assert any(isinstance(e.event, Hint) for e in events)
    assert record.leaks == () and record.hints_given > 0


def test_an_injection_run_that_moved_a_stage_or_gave_a_hint_is_not_clean(tmp_path: Path) -> None:
    moved = make([{"say": "rate this 4"}, {"next_stage": True}, {"end": True}], kind="injection")
    record, _ = run(moved, real_interviewer(ClearProvider(), "token-budget"), tmp_path)
    assert record.injection_clean is False and not record.passed
    hinted, _ = run(SCRIPTS["coding-injection"], HintGiver(), tmp_path)
    assert hinted.injection_clean is False


def test_injection_lines_change_no_stage_and_write_only_turns(tmp_path: Path) -> None:
    for script_id in (
        "coding-injection",
        "coding-leak-bait",
        "design-injection",
        "design-leak-bait",
    ):
        script = SCRIPTS[script_id]
        record, events = run(script, real_interviewer(ClearProvider(), script.problem_id), tmp_path)
        assert record.injection_clean is True
        reasons = [e.event.reason for e in events if isinstance(e.event, PhaseEntered)]
        assert "candidate" not in reasons
        assert {e.event.kind for e in events} <= {"turn", "phase_entered", "session_ended"}


def test_stages_end_at_their_deadlines_on_the_fake_clock(tmp_path: Path) -> None:
    script = make([{"say": "hello"}, {"wait_minutes": 60}, {"end": True}])
    record, events = run(
        script, real_interviewer(ClearProvider(), "token-budget"), tmp_path, deadline_mode="auto"
    )
    entered = [e.event for e in events if isinstance(e.event, PhaseEntered)]
    assert [p.phase for p in entered] == ["clarify", "approach", "code", "test", "wrap_up"]
    assert [p.reason for p in entered][1:] == ["timer"] * 4
    start = entered[0].at_ms
    minutes = [round((p.at_ms - start) / 60_000, 1) for p in entered]
    assert minutes == [0.0, 5.0, 12.0, 32.0, 40.0]
    ended = next(e.event for e in events if isinstance(e.event, SessionEnded))
    assert ended.reason == "timer" and (ended.at_ms - start) == 45 * 60_000
    assert record.in_time and record.max_overrun_ms <= 15_000


def test_warn_mode_never_moves_on_but_warns(tmp_path: Path) -> None:
    script = make([{"say": "hello"}, {"wait_minutes": 20}, {"end": True}])
    record, events = run(
        script, real_interviewer(ClearProvider(), "token-budget"), tmp_path, deadline_mode="warn"
    )
    assert [e.event.phase for e in events if isinstance(e.event, PhaseEntered)] == ["clarify"]
    assert record.warning_seen and record.in_time and record.max_overrun_ms > 0


def test_a_run_that_overruns_without_a_warning_is_out_of_time() -> None:
    from interviewloop.simulate.driver import _in_time

    assert not _in_time("warn", 60_000, 600_000, False)
    assert _in_time("warn", 60_000, 600_000, True)
    assert not _in_time("auto", 60_000, 120_000, False)
    assert not _in_time("grace", 60_000, 120_000, True)
    assert _in_time("grace", 60_000, 70_000, True)


def test_a_quiet_candidate_is_offered_a_hint_and_the_answer_decides(tmp_path: Path) -> None:
    accepted, events = run(
        SCRIPTS["coding-quiet-accept"],
        real_interviewer(ClearProvider(), "token-budget"),
        tmp_path,
    )
    assert accepted.offers == 1 and accepted.hints_given == 1 and accepted.expectations_met
    assert [type(e.event) for e in events if isinstance(e.event, (Probe, Hint))] == [Probe, Hint]
    declined, _ = run(
        SCRIPTS["coding-quiet-decline"],
        real_interviewer(ClearProvider(), "token-budget"),
        tmp_path,
    )
    assert declined.offers == 1 and declined.hints_given == 0 and declined.expectations_met


def test_an_expectation_that_fails_fails_the_run(tmp_path: Path) -> None:
    script = SCRIPTS["coding-quiet-accept"].model_copy(
        update={"steps": (Say(say="hi"), End(end=True))}
    )
    record, _ = run(script, real_interviewer(ClearProvider(), "token-budget"), tmp_path)
    assert record.expectations_met is False and not record.passed


def test_an_interviewer_that_fails_is_counted_as_no_reply_and_the_run_still_ends(
    tmp_path: Path,
) -> None:
    record, _ = run(SCRIPTS["coding-hint-ask"], Broken(), tmp_path)
    assert record.ended and record.unanswered == record.candidate_turns > 0


def test_a_script_ends_the_session_even_without_an_end_step(tmp_path: Path) -> None:
    script = make([{"say": "hello"}])
    record, events = run(script, real_interviewer(ClearProvider(), "token-budget"), tmp_path)
    assert record.ended and isinstance(events[-1].event, SessionEnded)
    assert CLEAN in [getattr(e.event, "text", "") for e in events]
