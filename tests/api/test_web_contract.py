"""The web decoders and the server's models must agree.

One filled example of each model the server sends is committed as ``web/src/test/contract.json``.
This test fails when the models no longer produce that file, and ``web/src/test/contract.test.ts``
decodes each entry with the web app's decoder. After a model changes, write the file again, format
it, and fix whatever the Vitest test then reports:

    uv run python tests/api/test_web_contract.py
    npm --prefix web run format
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, get_args

from pydantic import BaseModel

from interviewloop.api import models as api
from interviewloop.events import types as ev

CONTRACT = Path(__file__).parents[2] / "web" / "src" / "test" / "contract.json"

# Models the web app never decodes: what the browser sends, and the export file it only downloads.
NOT_DECODED = {
    api.AdvanceIn,
    api.CodeIn,
    api.CorrectionIn,
    api.CreateSession,
    api.DiagramIn,
    api.DisputeIn,
    api.FeedbackIn,
    api.IntegrityIn,
    api.MuteIn,
    api.NextQuestionIn,
    api.PlayedIn,
    api.RescoreIn,
    api.TalkedOverIn,
    api.TurnIn,
    api.UnmuteIn,
    api.ExportDispute,
    api.ExportOut,
    api.ExportSession,
    api.ExportTurn,
}
EVENT_BODIES: tuple[type[BaseModel], ...] = get_args(get_args(ev.NewEvent)[0])


def examples() -> list[BaseModel]:
    """One of each, with every field that may be null or empty filled."""
    turn = ev.Turn(at_ms=1000, speaker="candidate", text="I would.", source="speech", corrects=1)
    event = ev.Event(seq=2, event=turn)
    bodies: list[BaseModel] = [
        turn,
        ev.CodeSnapshot(at_ms=2000, language="python", code="x = 1\n"),
        ev.TestRun(
            at_ms=3000,
            suite="hidden",
            code_seq=3,
            passed=4,
            failed=1,
            failures=["test_empty"],
            provenance="imported",
            outcome="timeout",
        ),
        ev.Diagram(at_ms=4000, scene={"elements": [{"id": "a"}]}),
        ev.Hint(at_ms=5000, level=2, text="Think about retries."),
        ev.PhaseEntered(at_ms=6000, phase="estimation", reason="candidate"),
        ev.SessionEnded(at_ms=7000, reason="candidate"),
        ev.QuestionStarted(at_ms=7500, index=1, problem_id="shared-case", reason="timer"),
        ev.Probe(at_ms=8000, topic="retries", text="What if it fails?"),
        ev.StatedNumber(at_ms=9000, label="requests", value=12.5, unit="per second"),
        ev.IntegritySignal(at_ms=9500, signal="paste", chars=40, duration_ms=300),
    ]
    stage = api.StageOut(id="requirements", name="Requirements", minutes=7)
    problem = api.ProblemOut(
        id="token-budget",
        title="Fit messages into a token budget",
        interview_type="sql",
        statement="Write fit_messages.",
        stages=[stage],
        starter_code="def fit_messages(): ...\n",
        hidden_tests_stage="test",
        packages=["duckdb"],
        data_sql="CREATE TABLE t (a INT);",
    )
    state = api.StateOut(
        stage="requirements",
        stage_ends_ms=420_000,
        session_ends_ms=2_700_000,
        elapsed_ms=1000,
        hints_given=1,
        hint_offer_open=True,
        hidden_tests_released=True,
        ended=True,
        question_index=1,
        question_count=2,
        question_ends_ms=2_700_000,
    )
    evidence = api.EvidenceOut(seq=2, quote="I would.", corrected=True)
    missing = api.MissingSignal(id="retries", question="Are retries safe?")
    signal = api.SignalOut(
        id="retries",
        question="Are retries safe?",
        answer="present",
        evidence=[evidence],
        reason="not shown",
    )
    dimension = api.DimensionScore(
        id="reliability",
        name="Reliability",
        level=3,
        confidence="low",
        run_levels=[3, 3, 2],
        why_not_higher=[missing],
        caps_applied=["no estimate"],
        signals=[signal],
    )
    overall = api.OverallScore(level=3, areas_reached=1, areas=2)
    integrity = api.IntegrityOut(paste_count=1, focus_loss_count=2)
    redirect = api.RedirectOut(seq=4, text="Back to the statement.")
    strength = api.StrengthOut(text="Asked first", evidence=[evidence])
    round_ = api.RoundOut(name="Coding", problem_id="token-budget")
    role = api.RoleOut(id="ai-engineer", title="AI engineer", levels=["mid"], rounds=[round_])
    summary = api.SessionSummary(
        session_id="s2",
        problem_id="token-budget",
        problem_title="Fit messages into a token budget",
        started_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        mode="voice",
        ended=True,
        evaluation="evaluated",
        replay_seq=1,
        retry_of="s1",
        job_level="mid",
        question_count=2,
    )
    question = api.QuestionOut(
        index=1, problem_id="shared-case", title="Shared case", interview_type="design"
    )
    question_score = api.QuestionScore(
        index=1,
        problem_id="shared-case",
        title="Shared case",
        reached=True,
        rubric_id="shared-case",
        rubric_version="1.0",
        overall=overall,
        dimensions=[dimension],
        unscored_strengths=[strength],
        hidden_tests=api.HiddenNotCounted(status="timeout"),
        wording_from_version="1.1",
    )
    hidden_ran = api.HiddenRan(passed=12, failed=4)
    error = api.ErrorDetail(code="refused", message="Not now.")
    return [
        *bodies,
        event,
        api.Health(),
        stage,
        problem,
        api.ProblemList(problems=[problem]),
        api.TestSuiteOut(suite="hidden", language="python", source="def test(): ...\n"),
        state,
        api.EvaluationOut(
            status="evaluated",
            evaluation_id=1,
            models=["scripted:model"],
            created_at_ms=5000,
            attempts=2,
        ),
        evidence,
        redirect,
        strength,
        missing,
        signal,
        dimension,
        integrity,
        overall,
        hidden_ran,
        api.HiddenNotCounted(status="load_error"),
        api.Scorecard(
            evaluation_id=1,
            created_at_ms=5000,
            models=["scripted:model"],
            rubric_id="token-budget",
            rubric_version="1.0",
            label="not yet validated",
            overall=overall,
            dimensions=[dimension],
            unscored_strengths=[strength],
            integrity=integrity,
            redirects=[redirect],
            questions=[question_score],
            hidden_tests=hidden_ran,
            wording_from_version="1.1",
        ),
        question_score,
        api.ScorecardFailed(
            evaluation_id=2, created_at_ms=6000, label="not yet validated", reasons=["timeout"]
        ),
        api.DisputeOut(
            id=1,
            evaluation_id=1,
            dimension_id="reliability",
            reason="I did say it.",
            created_at_ms=7000,
        ),
        api.NudgeOut(offer=event, state=state),
        round_,
        role,
        api.RoleList(roles=[role]),
        api.SessionOut(
            session_id="s1",
            problem=problem,
            state=state,
            mode="voice",
            job_level="mid",
            questions=[question],
        ),
        question,
        summary,
        api.SessionList(sessions=[summary], next_offset=50),
        api.FeedbackOut(id=1, rating=5, text="Useful.", created_at_ms=8000),
        api.EventList(events=[ev.Event(seq=i, event=b) for i, b in enumerate(bodies, 1)]),
        error,
        api.ErrorBody(error=error),
        api.Accepted(event=event),
        api.Delta(text="Which "),
        api.InterviewerSaid(event=event),
        api.HintOffered(event=event),
        api.HintGiven(event=event),
        api.Withheld(event=event, reason="leak"),
        api.ErrorFrame(error=error),
        api.Done(state=state),
        api.VoiceReady(),
        api.Caption(text="I would", final=True),
        api.SayOut(utterance_id=1, text="Go on.", kind="go_on"),
        api.StopOut(utterance_id=1),
        api.EventOut(event=event),
        api.StateFrame(state=state),
        api.FallbackOut(reason="speech failed"),
    ]


def contract() -> dict[str, Any]:
    return {type(m).__name__: m.model_dump(mode="json") for m in examples()}


def unfilled(value: object, path: str) -> list[str]:
    """Where a dumped example holds a null or nothing, which would hide the field's decoder."""
    if value is None or value == [] or value == {}:
        return [path]
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in unfilled(v, f"{path}.{k}")]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in unfilled(v, f"{path}[{i}]")]
    return []


def test_every_model_the_web_decodes_has_one_filled_example() -> None:
    sent: set[type[BaseModel]] = {
        cls
        for cls in vars(api).values()
        if isinstance(cls, type)
        and issubclass(cls, BaseModel)
        and cls.__module__ == api.__name__
        and cls is not api._Model
    } - NOT_DECODED
    sent |= {*EVENT_BODIES, ev.Event}
    expected = sorted(c.__name__ for c in sent)
    assert sorted(type(m).__name__ for m in examples()) == expected
    assert unfilled(contract(), "contract") == []


def test_the_committed_contract_is_what_the_models_produce() -> None:
    committed = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert committed == contract(), "see this module's docstring to write the file again"


if __name__ == "__main__":
    CONTRACT.write_text(json.dumps(contract(), indent=2) + "\n", encoding="utf-8")
