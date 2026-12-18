import time
from pathlib import Path

from interviewloop.content_format import load_pair
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.findings import RunFindings
from interviewloop.evaluator.levels import score_run
from interviewloop.evaluator.quotes import check_quotes
from interviewloop.events import CodeSnapshot, Event, NewEvent, TestRun, Turn

PROBLEM = Path(__file__).parent / "fixtures" / "problem"


def test_scoring_a_200_event_session_takes_under_a_second() -> None:
    problem, rubric = load_pair(PROBLEM)
    bodies: list[NewEvent] = []
    for i in range(100):
        bodies.append(
            Turn(at_ms=i, speaker="candidate", text=f"candidate sentence number {i} " * 20)
        )
        bodies.append(CodeSnapshot(at_ms=i, language="python", code=f"x_{i} = {i}\n" * 40))
    bodies[-1] = TestRun(
        at_ms=999, suite="hidden", code_seq=199, passed=8, failed=2, provenance="browser"
    )
    events = [Event(seq=i, event=b) for i, b in enumerate(bodies, start=1)]
    findings = RunFindings.model_validate(
        {
            "signals": {
                s.id: {
                    "answer": "present",
                    "evidence": [{"seq": 2 * n + 1, "quote": f"candidate sentence number {n}"}],
                }
                for n, s in enumerate(rubric.signals)
            }
        }
    )
    started = time.perf_counter()
    facts = compute_facts(events, problem)
    errors = check_quotes(findings, events)
    score_run(rubric, findings, facts)
    elapsed = time.perf_counter() - started
    assert errors == []
    assert elapsed < 1.0
