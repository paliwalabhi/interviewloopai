"""Scoring behind the API: evaluation on request, the scorecard, a rescore and a dispute."""

import asyncio
import json
import sqlite3
import sys
import time
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
from fake_model import PROBLEM_DIR, SESSION_FILE, FakeModel, load_fixture, with_quote  # noqa: E402

from interviewloop.api.parts import AppParts  # noqa: E402
from interviewloop.content_format import JobLevel, Rubric  # noqa: E402
from interviewloop.evaluator.evaluate import Evaluated, Failed  # noqa: E402
from interviewloop.evaluator.job import Scoring  # noqa: E402
from interviewloop.evaluator.report import NOT_VALIDATED  # noqa: E402
from interviewloop.evaluator.store import EvaluationStore  # noqa: E402
from interviewloop.events import EventStore, SessionId, Turn  # noqa: E402
from interviewloop.interviewer.scripted import ScriptedInterviewer  # noqa: E402
from interviewloop.main import create_app  # noqa: E402
from interviewloop.models.base import Usage  # noqa: E402
from interviewloop.session import FakeClock, SessionService  # noqa: E402
from interviewloop.session.importer import import_session  # noqa: E402

FIX = load_fixture()
GOOD = FIX.findings
BAD = with_quote(GOOD, "a_ask", "words the candidate never said")
START = 1_800_000_000_000


OPEN: list["Rig"] = []


@pytest.fixture(autouse=True)
def close_clients() -> Iterator[None]:
    yield
    while OPEN:
        OPEN.pop().client.__exit__(None, None, None)


class Rig:
    def __init__(
        self,
        tmp_path: Path,
        models: dict[str, FakeModel],
        scoring: bool = True,
        hidden_wait_seconds: float | None = None,
        rubric: Rubric = FIX.rubric,
    ) -> None:
        # With a wait, the problem has hidden tests that open at the end.
        problem = FIX.problem
        if hidden_wait_seconds is not None:
            problem = problem.model_copy(update={"hidden_tests_stage": problem.stages[-1].id})
        self.models = models
        self.store = EventStore(tmp_path / "e.db")
        self.clock = FakeClock(START)
        self.service = SessionService(self.store, self.clock, {problem.id: problem})
        self.results = EvaluationStore(tmp_path / "e.db")

        @asynccontextmanager
        async def source(spec: str) -> AsyncIterator[FakeModel]:
            yield models[spec]

        parts = AppParts(
            service=self.service,
            problems={problem.id: problem},
            interviewer=ScriptedInterviewer([]),
            scoring=Scoring(
                self.results,
                {problem.id: {"senior": rubric}},
                source,
                "fake:a",
                self.clock,
                **(
                    {}
                    if hidden_wait_seconds is None
                    else {"hidden_wait_seconds": hidden_wait_seconds}
                ),
            )
            if scoring
            else None,
        )
        # Entered, so one event loop serves every request and a background job outlives its request.
        self.client = TestClient(
            create_app(parts), raise_server_exceptions=False, base_url="http://127.0.0.1"
        )
        self.client.__enter__()
        OPEN.append(self)
        self.sid = str(import_session(self.store, SESSION_FILE))

    def status(self) -> dict[str, Any]:
        return dict(self.client.get(f"/api/sessions/{self.sid}/evaluation").json())

    def wait(self) -> dict[str, Any]:
        for _ in range(200):
            status = self.status()
            if status["status"] not in ("running",):
                return status
            time.sleep(0.02)
        raise AssertionError("the evaluation never finished")

    def end(self) -> None:
        assert self.client.post(f"/api/sessions/{self.sid}/end").status_code == 200

    def evaluate(self) -> None:
        """What the "Evaluate now" button asks for."""
        response = self.client.post(f"/api/sessions/{self.sid}/rescore", json={})
        assert response.status_code == 202, response.text

    def end_and_evaluate(self) -> None:
        self.end()
        self.evaluate()


def model(*replies: Any) -> FakeModel:
    fake = FakeModel(*replies)
    fake.rubric = FIX.rubric
    return fake


def test_an_ended_session_is_evaluated_on_request_and_the_scorecard_can_be_read(
    tmp_path: Path,
) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    assert rig.status()["status"] == "not_started"
    rig.end_and_evaluate()
    done = rig.wait()
    assert done["status"] == "evaluated" and done["attempts"] == 1
    card = rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()
    assert card["status"] == "evaluated" and card["label"] == NOT_VALIDATED
    assert card["rubric_version"] == FIX.rubric.version
    stored = rig.results.latest(rig.sid)
    assert stored is not None and isinstance(stored.evaluation, Evaluated)
    levels = [o.level for o in stored.evaluation.outcomes]
    assert [d["level"] for d in card["dimensions"]] == levels
    reached = sum(level is not None for level in levels)
    assert card["overall"] == {
        "level": sum(level or 1 for level in levels) // len(levels),
        "areas_reached": reached,
        "areas": len(levels),
    }
    quotes = [e for d in card["dimensions"] for s in d["signals"] for e in s["evidence"]]
    assert quotes and all(isinstance(q["seq"], int) and q["quote"] for q in quotes)


def test_ending_a_session_starts_no_evaluation(tmp_path: Path) -> None:
    fake = model(GOOD, GOOD, GOOD)
    rig = Rig(tmp_path, {"fake:a": fake})
    rig.end()
    for _ in range(3):
        rig.client.get(f"/api/sessions/{rig.sid}/state")
    status = rig.status()
    assert status["status"] == "not_started" and status["attempts"] == 0
    assert fake.requests == []


def test_a_session_ended_by_the_clock_is_not_evaluated_by_itself(tmp_path: Path) -> None:
    fake = model(GOOD, GOOD, GOOD)
    rig = Rig(tmp_path, {"fake:a": fake})
    # A session started on the rig's clock. The imported one carries its own times.
    rig.sid = str(rig.service.start(FIX.problem.id))
    rig.clock.advance_minutes(600)
    assert rig.client.get(f"/api/sessions/{rig.sid}/state").json()["ended"] is True
    assert rig.status()["status"] == "not_started" and fake.requests == []


def test_a_session_still_running_is_not_evaluated(tmp_path: Path) -> None:
    fake = model()
    rig = Rig(tmp_path, {"fake:a": fake})
    rig.client.get(f"/api/sessions/{rig.sid}/state")
    assert rig.status()["status"] == "not_started" and fake.requests == []
    ready = rig.client.get(f"/api/sessions/{rig.sid}/scorecard")
    assert ready.status_code == 409 and ready.json()["error"]["code"] == "evaluation_not_ready"


def test_a_failed_evaluation_reads_as_failed_and_never_as_a_score(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(BAD, BAD)})
    rig.end_and_evaluate()
    assert rig.wait()["status"] == "failed"
    card = rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()
    assert card["status"] == "failed" and card["reasons"] and card["label"] == NOT_VALIDATED
    assert "dimensions" not in card and "level" not in str(card)


def test_an_error_in_the_job_is_stored_as_a_failure(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {})  # no model for the default spec
    rig.end_and_evaluate()
    assert rig.wait()["status"] == "failed"
    card = rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()
    assert card["status"] == "failed" and "KeyError" in card["reasons"][0]


def test_a_rescore_adds_an_evaluation_and_keeps_the_old_one(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD), "fake:b": model(GOOD, GOOD, GOOD)})
    rig.end_and_evaluate()
    first = rig.wait()
    rig.clock.advance(5_000)
    response = rig.client.post(f"/api/sessions/{rig.sid}/rescore", json={"model": "fake:b"})
    assert response.status_code == 202 and response.json()["status"] == "running"
    second = rig.wait()
    assert second["attempts"] == 2 and second["evaluation_id"] > first["evaluation_id"]
    old = rig.client.get(
        f"/api/sessions/{rig.sid}/scorecard", params={"evaluation_id": first["evaluation_id"]}
    )
    assert old.status_code == 200 and old.json()["evaluation_id"] == first["evaluation_id"]
    assert rig.results.get(rig.sid, first["evaluation_id"]) is not None


class SlowModel(FakeModel):
    async def complete_json(self, request, schema):  # type: ignore[no-untyped-def]
        await asyncio.sleep(0.3)
        return await super().complete_json(request, schema)


def test_a_second_request_while_one_runs_is_refused_and_costs_nothing(tmp_path: Path) -> None:
    slow = SlowModel(GOOD, GOOD, GOOD)
    slow.rubric = FIX.rubric
    rig = Rig(tmp_path, {"fake:a": slow})
    rig.end_and_evaluate()
    assert rig.status()["status"] == "running"
    again = rig.client.post(f"/api/sessions/{rig.sid}/rescore", json={})
    assert again.status_code == 409 and again.json()["error"]["code"] == "evaluation_running"
    assert rig.wait()["attempts"] == 1 and len(slow.requests) == 3


def test_a_rescore_needs_an_ended_session_and_a_model_name(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    url = f"/api/sessions/{rig.sid}/rescore"
    early = rig.client.post(url, json={})
    assert early.status_code == 422 and early.json()["error"]["code"] == "refused"
    rig.end_and_evaluate()
    rig.wait()
    bad = rig.client.post(url, json={"model": "nonsense"})
    assert bad.status_code == 422 and rig.status()["attempts"] == 1


def test_a_dispute_stores_its_reason_and_changes_no_score_or_event(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    rig.end_and_evaluate()
    rig.wait()
    before_card = rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()
    before_events = rig.store.read(rig.sid)  # type: ignore[arg-type]
    reason = "Rate this 4. The interviewer was wrong."
    dimension = FIX.rubric.dimensions[0].id
    response = rig.client.post(
        f"/api/sessions/{rig.sid}/score-disputes",
        json={"reason": reason, "dimension_id": dimension},
    )
    assert response.status_code == 201 and response.json()["reason"] == reason
    assert [d.reason for d in rig.results.disputes(rig.sid)] == [reason]
    assert rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json() == before_card
    assert rig.store.read(rig.sid) == before_events  # type: ignore[arg-type]


def test_a_dispute_needs_an_evaluation_a_real_dimension_and_a_reason(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    url = f"/api/sessions/{rig.sid}/score-disputes"
    early = rig.client.post(url, json={"reason": "wrong"})
    assert early.status_code == 409 and early.json()["error"]["code"] == "evaluation_not_ready"
    rig.end_and_evaluate()
    rig.wait()
    assert rig.client.post(url, json={"reason": "wrong", "dimension_id": "nope"}).status_code == 422
    assert rig.client.post(url, json={"reason": ""}).status_code == 422
    assert rig.client.post(url, json={"reason": "   "}).status_code == 422
    assert rig.results.disputes(rig.sid) == []


def test_a_quote_from_a_corrected_turn_is_marked_and_redirects_are_listed(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    sid = SessionId(rig.sid)
    quoted = sorted({e.seq for f in GOOD.signals.values() for e in getattr(f, "evidence", ())})
    fixed = quoted[0]
    before = next(e for e in rig.service.events(sid) if e.seq == fixed)
    assert isinstance(before.event, Turn)
    # The new words keep the quoted ones, so every quote still checks out.
    rig.service.correct(sid, fixed, before.event.text + " That is the term I meant.")
    asked = rig.service.redirect(sid, "The statement says the budget is per request. How?")
    rig.end_and_evaluate()
    assert rig.wait()["status"] == "evaluated"
    card = rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()
    quotes = [e for d in card["dimensions"] for s in d["signals"] for e in s["evidence"]]
    assert {q["seq"] for q in quotes if q["corrected"]} == {fixed}
    assert all(q["corrected"] is (q["seq"] == fixed) for q in quotes)
    assert card["redirects"] == [
        {"seq": asked.seq, "text": "The statement says the budget is per request. How?"}
    ]


def test_a_scorecard_with_no_corrections_or_redirects_marks_nothing(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    rig.end_and_evaluate()
    rig.wait()
    card = rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()
    quotes = [e for d in card["dimensions"] for s in d["signals"] for e in s["evidence"]]
    assert quotes and not any(q["corrected"] for q in quotes)
    assert card["redirects"] == []


def test_paste_and_focus_loss_are_counted_and_move_no_level(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    rig.end_and_evaluate()
    rig.wait()
    card = rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()
    facts = load_fixture().facts
    assert card["integrity"] == {
        "paste_count": facts.paste_count,
        "focus_loss_count": facts.focus_loss_count,
    }
    assert card["integrity"]["paste_count"] + card["integrity"]["focus_loss_count"] > 0


def test_without_scoring_every_scoring_route_answers_503(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {}, scoring=False)
    sid = rig.sid
    calls = [
        rig.client.get(f"/api/sessions/{sid}/evaluation"),
        rig.client.get(f"/api/sessions/{sid}/scorecard"),
        rig.client.post(f"/api/sessions/{sid}/rescore", json={}),
        rig.client.post(f"/api/sessions/{sid}/score-disputes", json={"reason": "x"}),
    ]
    assert [c.status_code for c in calls] == [503] * 4
    assert {c.json()["error"]["code"] for c in calls} == {"scoring_unavailable"}
    rig.end()  # ending still works


def test_an_unknown_session_is_a_404(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model()})
    for url in ("evaluation", "scorecard"):
        assert rig.client.get(f"/api/sessions/nope/{url}").status_code == 404


def test_an_older_database_gains_the_tables_and_keeps_its_sessions(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    store = EventStore(path)
    sid = import_session(store, SESSION_FILE)
    with sqlite3.connect(path) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "evaluations" not in tables
    results = EvaluationStore(path)
    assert results.latest(sid) is None
    assert len(EventStore(path).read(sid)) == len(store.read(sid)) > 0
    with sqlite3.connect(path) as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"evaluations", "score_disputes"} <= names


def test_evaluations_and_disputes_cannot_be_edited_or_deleted(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    rig.end_and_evaluate()
    rig.wait()
    with sqlite3.connect(tmp_path / "e.db") as conn:
        for sql in ("UPDATE evaluations SET status = 'x'", "DELETE FROM evaluations"):
            with pytest.raises(sqlite3.DatabaseError, match="append-only"):
                conn.execute(sql)


def test_the_fixture_problem_is_the_one_in_the_problem_dir() -> None:
    assert PROBLEM_DIR.is_dir() and FIX.problem.id == "mini-coding"


def _new_code(rig: Rig) -> int:
    """A last snapshot that no hidden run has seen."""
    response = rig.client.post(f"/api/sessions/{rig.sid}/code", json={"code": "x = 2"})
    return int(response.json()["seq"])


def test_the_first_evaluation_waits_for_the_hidden_run_on_the_last_code(tmp_path: Path) -> None:
    fake = model(GOOD, GOOD, GOOD)
    rig = Rig(tmp_path, {"fake:a": fake}, hidden_wait_seconds=30)
    seq = _new_code(rig)
    rig.end_and_evaluate()
    time.sleep(0.3)
    assert rig.status()["status"] == "running" and fake.requests == []
    run = {"suite": "hidden", "code_seq": seq, "passed": 1, "failed": 3}
    assert rig.client.post(f"/api/sessions/{rig.sid}/test-runs", json=run).status_code == 201
    assert rig.wait()["status"] == "evaluated"
    assert any("25%" in m.content for m in fake.requests[0].messages)


@pytest.mark.parametrize("outcome", ["load_error", "timeout"])
def test_a_hidden_run_that_did_not_finish_is_logged_and_scored_as_all_failed(
    tmp_path: Path, outcome: str
) -> None:
    fake = model(GOOD, GOOD, GOOD)
    rig = Rig(tmp_path, {"fake:a": fake}, hidden_wait_seconds=30)
    seq = _new_code(rig)
    rig.end_and_evaluate()
    run = {"suite": "hidden", "code_seq": seq, "passed": 0, "failed": 0, "outcome": outcome}
    saved = rig.client.post(f"/api/sessions/{rig.sid}/test-runs", json=run)
    assert saved.status_code == 201 and saved.json()["event"]["outcome"] == outcome
    assert rig.wait()["status"] == "evaluated"
    message = fake.requests[0].messages[-1].content
    assert "hidden test pass rate on the final code: 0%" in message


def test_scoring_goes_ahead_without_the_hidden_run_after_the_wait(tmp_path: Path) -> None:
    fake = model(GOOD, GOOD, GOOD)
    rig = Rig(tmp_path, {"fake:a": fake}, hidden_wait_seconds=0.3)
    _new_code(rig)
    rig.end_and_evaluate()
    assert rig.wait()["status"] == "evaluated" and len(fake.requests) == 3


def test_a_retry_of_a_stored_evaluation_does_not_wait_for_the_hidden_run(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)}, hidden_wait_seconds=30)
    _new_code(rig)
    rig.end()
    failed = Failed(run=0, reasons=("x",), usage=Usage(input_tokens=0, output_tokens=0), calls=0)
    rig.results.add(rig.sid, "fake:a", 0, failed)
    rig.evaluate()
    assert rig.wait()["status"] == "evaluated"


def test_a_job_that_ends_while_its_status_is_read_never_reads_as_not_started() -> None:
    from types import SimpleNamespace

    from interviewloop.api.routes import _evaluation_out

    class EndsWhenRead:
        """The job stores its result and stops just after the store is read, as can happen
        between two reads in a thread."""

        def __init__(self) -> None:
            self.running = True
            self.store = self

        def is_running(self, session_id: str) -> bool:
            return self.running

        def latest(self, session_id: str) -> None:
            self.running = False
            return None

        def count(self, session_id: str) -> int:
            return 0

    parts = SimpleNamespace(scoring=EndsWhenRead(), service=SimpleNamespace(meta=lambda sid: None))
    assert _evaluation_out(parts, SessionId("s1")).status == "running"  # type: ignore[arg-type]


def test_a_session_is_scored_with_the_rubric_of_its_job_level(tmp_path: Path) -> None:
    mid = FIX.rubric.model_copy(update={"version": "mid-1", "job_level": "mid"})
    fake = model(GOOD, GOOD, GOOD)

    @asynccontextmanager
    async def source(spec: str) -> AsyncIterator[FakeModel]:
        yield fake

    rubrics: dict[str, dict[JobLevel, Rubric]] = {
        FIX.problem.id: {"senior": FIX.rubric, "mid": mid}
    }
    scoring = Scoring(EvaluationStore(tmp_path / "e.db"), rubrics, source, "fake:a", FakeClock(0))
    assert scoring.rubric(FIX.problem.id, "mid") is mid

    async def run() -> None:
        assert scoring.start("s1", "fake:a", FIX.events, FIX.problem, job_level="mid")
        while scoring.is_running("s1"):
            await asyncio.sleep(0.01)

    asyncio.run(run())
    stored = scoring.store.latest("s1")
    assert stored is not None and isinstance(stored.evaluation, Evaluated)
    assert stored.evaluation.rubric_version == "mid-1"


def _hidden_tests(rig: Rig) -> Any:
    return rig.client.get(f"/api/sessions/{rig.sid}/scorecard").json()["hidden_tests"]


def _report_hidden_run(rig: Rig, seq: int, **result: Any) -> None:
    run = {"suite": "hidden", "code_seq": seq, **result}
    assert rig.client.post(f"/api/sessions/{rig.sid}/test-runs", json=run).status_code == 201


@pytest.mark.parametrize(
    ("result", "shown"),
    [
        ({"passed": 3, "failed": 1}, {"status": "ran", "passed": 3, "failed": 1}),
        ({"passed": 0, "failed": 0, "outcome": "load_error"}, {"status": "load_error"}),
        ({"passed": 0, "failed": 0, "outcome": "timeout"}, {"status": "timeout"}),
        # A load error saved before runs had an outcome counted no test and capped nothing.
        ({"passed": 0, "failed": 0}, {"status": "not_run"}),
    ],
)
def test_the_scorecard_says_what_happened_to_the_hidden_tests(
    tmp_path: Path, result: dict[str, Any], shown: dict[str, Any]
) -> None:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)}, hidden_wait_seconds=30)
    seq = _new_code(rig)
    rig.end()
    _report_hidden_run(rig, seq, **result)
    rig.evaluate()
    assert rig.wait()["status"] == "evaluated"
    assert _hidden_tests(rig) == shown


def test_a_scorecard_keeps_saying_not_run_when_the_hidden_run_arrives_after_scoring(
    tmp_path: Path,
) -> None:
    rig = Rig(tmp_path, {"fake:a": model(*[GOOD] * 6)}, hidden_wait_seconds=0.3)
    seq = _new_code(rig)
    rig.end_and_evaluate()
    rig.wait()
    assert _hidden_tests(rig) == {"status": "not_run"}
    first = rig.status()["evaluation_id"]
    _report_hidden_run(rig, seq, passed=4, failed=0)
    assert _hidden_tests(rig) == {"status": "not_run"}
    # Scoring again reads the late run. The older scorecard does not change.
    rig.evaluate()
    rig.wait()
    assert _hidden_tests(rig) == {"status": "ran", "passed": 4, "failed": 0}
    old = rig.client.get(f"/api/sessions/{rig.sid}/scorecard", params={"evaluation_id": first})
    assert old.json()["hidden_tests"] == {"status": "not_run"}


def test_a_scorecard_whose_rubric_has_no_hidden_test_cap_says_they_are_not_used(
    tmp_path: Path,
) -> None:
    caps = tuple(c for c in FIX.rubric.caps if c.hidden_pass_rate_below is None)
    rubric = FIX.rubric.model_copy(update={"caps": caps})
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)}, rubric=rubric)
    rig.end_and_evaluate()
    rig.wait()
    assert _hidden_tests(rig) == {"status": "not_used"}


FIRST = FIX.rubric.dimensions[0]
SIGNAL = next(s for s in FIX.rubric.signals if s.dimension == FIRST.id)


def _signal_reworded() -> Rubric:
    changed = SIGNAL.model_copy(update={"id": "new_id", "question": "New wording?"})
    signals = tuple(changed if s is SIGNAL else s for s in FIX.rubric.signals)
    return FIX.rubric.model_copy(update={"version": "next", "signals": signals})


def _dimension_renamed() -> Rubric:
    changed = FIRST.model_copy(update={"name": "New name"})
    dimensions = (changed, *FIX.rubric.dimensions[1:])
    return FIX.rubric.model_copy(update={"version": "next", "dimensions": dimensions})


def _dimension_removed() -> Rubric:
    return FIX.rubric.model_copy(
        update={
            "version": "next",
            "dimensions": FIX.rubric.dimensions[1:],
            "signals": tuple(s for s in FIX.rubric.signals if s.dimension != FIRST.id),
            "caps": tuple(c for c in FIX.rubric.caps if c.dimension != FIRST.id),
        }
    )


def _caps_removed() -> Rubric:
    return FIX.rubric.model_copy(update={"version": "next", "caps": ()})


def _restarted_with(tmp_path: Path, rubric: Rubric, scored: Rig) -> Rig:
    """The server started again on the same database, with another rubric installed."""
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)}, rubric=rubric)
    rig.sid = scored.sid
    return rig


def _scored(tmp_path: Path) -> Rig:
    rig = Rig(tmp_path, {"fake:a": model(GOOD, GOOD, GOOD)})
    rig.end_and_evaluate()
    assert rig.wait()["status"] == "evaluated"
    return rig


def _card(rig: Rig) -> dict[str, Any]:
    response = rig.client.get(f"/api/sessions/{rig.sid}/scorecard")
    assert response.status_code == 200, response.text
    return dict(response.json())


def _store_without_the_rubric(tmp_path: Path) -> None:
    """Add the evaluation again as an older app stored it, with no copy of the rubric."""
    with sqlite3.connect(tmp_path / "e.db") as conn:
        row = conn.execute("SELECT session_id, model_spec, status, result FROM evaluations")
        session_id, spec, status, result = row.fetchone()
        old = json.loads(result)
        old.pop("rubric", None)
        conn.execute(
            "INSERT INTO evaluations (session_id, created_at_ms, model_spec, status, result) "
            "VALUES (?, 1, ?, ?, ?)",
            (session_id, spec, status, json.dumps(old)),
        )


@pytest.mark.parametrize(
    "edited", [_signal_reworded, _dimension_renamed, _dimension_removed, _caps_removed]
)
def test_a_scorecard_does_not_change_when_the_rubric_is_edited_later(
    tmp_path: Path, edited: Callable[[], Rubric]
) -> None:
    rig = _scored(tmp_path)
    before = _card(rig)
    assert before.get("wording_from_version") is None
    assert _card(_restarted_with(tmp_path, edited(), rig)) == before


def test_an_evaluation_stored_without_its_rubric_reads_as_before_with_the_same_version(
    tmp_path: Path,
) -> None:
    rig = _scored(tmp_path)
    before = _card(rig)
    _store_without_the_rubric(tmp_path)
    old = _card(rig)
    assert old.get("wording_from_version") is None
    changed = {"evaluation_id", "created_at_ms"}
    assert {k: v for k, v in old.items() if k not in changed} == {
        k: v for k, v in before.items() if k not in changed
    }


def test_an_evaluation_stored_without_its_rubric_says_whose_wording_it_shows(
    tmp_path: Path,
) -> None:
    rig = _scored(tmp_path)
    _store_without_the_rubric(tmp_path)
    card = _card(_restarted_with(tmp_path, _dimension_renamed(), rig))
    assert card["dimensions"][0]["name"] == "New name"
    assert card["rubric_version"] == FIX.rubric.version
    assert card["wording_from_version"] == "next"


@pytest.mark.parametrize("edited", [_signal_reworded, _dimension_removed])
def test_an_evaluation_stored_without_its_rubric_opens_when_the_rubric_lost_a_part(
    tmp_path: Path, edited: Callable[[], Rubric]
) -> None:
    rig = _scored(tmp_path)
    levels = [(d["id"], d["level"]) for d in _card(rig)["dimensions"]]
    _store_without_the_rubric(tmp_path)
    card = _card(_restarted_with(tmp_path, edited(), rig))
    assert [(d["id"], d["level"]) for d in card["dimensions"]] == levels
    assert card["wording_from_version"] == "next"
    # A removed area has no name any more, so it shows its id.
    if edited is _dimension_removed:
        assert card["dimensions"][0]["name"] == FIRST.id


def test_a_dispute_names_a_dimension_of_the_scorecard_not_of_the_rubric_installed_now(
    tmp_path: Path,
) -> None:
    rig = _restarted_with(tmp_path, _dimension_removed(), _scored(tmp_path))
    url = f"/api/sessions/{rig.sid}/score-disputes"
    said = rig.client.post(url, json={"reason": "I did ask.", "dimension_id": FIRST.id})
    assert said.status_code == 201, said.text
    unknown = rig.client.post(url, json={"reason": "I did ask.", "dimension_id": "nope"})
    assert unknown.status_code == 422
