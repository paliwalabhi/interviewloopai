"""What the app sends holds no rubric text: every prompt the interviewer's models get, and the
problem as the API returns it to the browser.

The server is built as ``interviewloop serve`` builds it, with a model that records each request.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from interviewloop.api.parts import AppParts
from interviewloop.content_format import Problem, Rubric, load_problem_rubrics, roles_by_problem
from interviewloop.content_format.views import leaked_strings
from interviewloop.events import (
    CodeSnapshot,
    Event,
    EventStore,
    NewEvent,
    PhaseEntered,
    Probe,
    TestRun,
    Turn,
)
from interviewloop.interviewer import numbers
from interviewloop.interviewer.listener import Listener, listener_system
from interviewloop.interviewer.prompt import (
    ECHO_NOTE,
    HINT_ANSWER_SYSTEM,
    HINT_DECISION_SYSTEM,
    RETRY_NOTE,
    SPOKEN_NOTE,
    STAGE_SYSTEM,
    system_prompt,
)
from interviewloop.interviewer.types import TurnContext
from interviewloop.main import create_app
from interviewloop.models.base import Completion, ModelRequest, T, Usage
from interviewloop.server import build_parts
from interviewloop.session import HINT_OFFER_TOPIC, FakeClock, state_from_events
from interviewloop.settings import InterviewSettings

PROBLEMS_DIR = Path(__file__).parents[2] / "content" / "problems"
CONTENT = {
    folder.name: load_problem_rubrics(folder)
    for folder in sorted(PROBLEMS_DIR.iterdir())
    if (folder / "problem.toml").is_file()
}
NOW_MS = 60_000
QUESTION = "Which inputs would you check before anything else?"
ANSWERS: dict[str, dict[str, object]] = {
    "StageCall": {"stage": ""},
    "HintDecision": {"give_hint": False},
    "HintAnswer": {"accepts": False},
    "ListenerVerdict": {"assessment": "on_track", "finished": True, "reason": "ok"},
    "ProposedNumbers": {"numbers": []},
}


class Recorder:
    """A model that keeps every request. Its reply is narration, so the reply is asked twice."""

    spec = "fake:recorder"

    def __init__(self) -> None:
        self.requests: list[ModelRequest] = []

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        self.requests.append(request)
        yield "I should ask the candidate."

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.requests.append(request)
        value = schema.model_validate(ANSWERS[schema.__name__])
        return Completion(value=value, usage=Usage(input_tokens=1, output_tokens=1), model="fake")


def _build(tmp_path: Path, model: Recorder) -> AppParts:
    @asynccontextmanager
    async def no_scoring(spec: str) -> AsyncIterator[Recorder]:
        raise AssertionError(f"nothing is scored here, asked for {spec}")
        yield model

    return build_parts(
        model,
        problems_dir=PROBLEMS_DIR,
        store=EventStore(tmp_path / "events.db"),
        clock=FakeClock(0),
        settings=InterviewSettings(_env_file=None),
        db_path=tmp_path / "events.db",
        scoring_source=no_scoring,
        scoring_model="fake:none",
    )


def _conversations(problem: Problem, stage: str, code: str | None) -> list[list[NewEvent]]:
    """One history for each way a turn can go: a request for help, an answer to a hint offer and
    a question repeated back."""
    start: list[NewEvent] = [PhaseEntered(at_ms=0, phase=stage, reason="start")]
    if code is not None:
        start += [
            CodeSnapshot(at_ms=1, language="python", code=code),
            TestRun(
                at_ms=2,
                suite="visible",
                code_seq=2,
                passed=0,
                failed=1,
                failures=["test_example"],
                provenance="browser",
            ),
        ]

    def said(text: str) -> Turn:
        return Turn(at_ms=NOW_MS, speaker="candidate", text=text)

    return [
        [*start, said("Can I have a hint?")],
        [
            *start,
            Probe(at_ms=3, topic=HINT_OFFER_TOPIC, text="Would you like a hint?"),
            said("No, thank you."),
        ],
        [*start, Turn(at_ms=3, speaker="interviewer", text=QUESTION), said(QUESTION)],
    ]


async def _prompts(parts: AppParts, model: Recorder, problem: Problem) -> list[ModelRequest]:
    """Every request the app makes about this problem while the interview runs."""
    assert parts.numbers is not None
    listener = Listener(model, {})
    files = parts.files.get(problem.id)
    code = files.starter_code if files else None
    model.requests.clear()
    for stage in problem.stages:
        for history in _conversations(problem, stage.id, code):
            events = [Event(seq=i, event=e) for i, e in enumerate(history, start=1)]
            for spoken in (False, True):
                context = TurnContext(
                    session_id="s1",  # type: ignore[arg-type]
                    problem=problem,
                    events=events,
                    state=state_from_events(events, problem, NOW_MS),
                    mode="checked",
                    elapsed_ms=NOW_MS,
                    spoken=spoken,
                )
                async for _ in parts.interviewer.reply(context):
                    pass
    await listener.judge(problem, ["First I ask."], "Then I answer.", code=code, drawing="a box")
    # A turn with a number word, so a design problem sends it to the number extractor. No event
    # is written, because the recorder proposes no number.
    await numbers.record_stated_numbers(
        parts.service,
        parts.numbers,
        "s1",  # type: ignore[arg-type]
        problem,
        "I assume about one request each.",
    )
    return list(model.requests)


def _sent(request: ModelRequest) -> str:
    return "\n".join([request.system, *(message.content for message in request.messages)])


def _prompt_leaks(
    requests: list[ModelRequest], problem: Problem, rubrics: list[Rubric]
) -> set[str]:
    found: set[str] = set()
    for request in requests:
        text = _sent(request)
        # The number extractor is offered the range labels, never their numbers, so that a number
        # is written under the label the scorecard matches on (docs/interviewer.md).
        offered = (
            {r.label for r in problem.reference_ranges}
            if request.system == numbers.SYSTEM_PROMPT
            else set()
        )
        for rubric in rubrics:
            found |= set(leaked_strings(text, problem, rubric)) - offered
        found |= {hint.text for hint in problem.hints if hint.text in text}
    return found


def _values(value: Any) -> list[str]:
    """Every string and number in a response. Stage minutes are numbers the candidate is meant
    to see, and can equal the bound of a reference range."""
    if isinstance(value, dict):
        return [text for key, item in value.items() if key != "minutes" for text in _values(item)]
    if isinstance(value, list):
        return [text for item in value for text in _values(item)]
    if value is None or isinstance(value, bool):
        return []
    return [str(value)]


def _browser_problem(parts: AppParts, problem: Problem) -> str:
    """The problem as the API returns it: in the list, in a new session and in its test files."""
    client = TestClient(create_app(parts), base_url="http://127.0.0.1")
    listed = client.get("/api/problems")
    assert listed.status_code == 200, listed.text
    [entry] = [p for p in listed.json()["problems"] if p["id"] == problem.id]
    created = client.post("/api/sessions", json={"problem_id": problem.id})
    assert created.status_code == 201, created.text
    session = created.json()
    received = [entry, session["problem"], session["questions"]]

    files = parts.files[problem.id]
    base = f"/api/sessions/{session['session_id']}"
    if files.visible_tests is not None:
        visible = client.get(f"{base}/visible-tests")
        assert visible.status_code == 200, visible.text
        received.append(visible.json())
    if files.hidden_tests is not None:
        # They open when the interview leaves the stage that releases them.
        for stage in problem.stages[:-1]:
            moved = client.post(f"{base}/advance", json={"from_stage": stage.id})
            assert moved.status_code == 200, moved.text
        hidden = client.get(f"{base}/hidden-tests")
        assert hidden.status_code == 200, hidden.text
        received.append(hidden.json())
    return "\n".join(_values(received))


def _browser_leaks(text: str, problem: Problem, rubrics: list[Rubric]) -> set[str]:
    found: set[str] = set()
    for rubric in rubrics:
        found |= set(leaked_strings(text, problem, rubric))
    private = [s.goal for s in problem.stages] + [h.text for h in problem.hints]
    return found | {secret for secret in [*private, *problem.facts] if secret in text}


@pytest.mark.parametrize("problem_id", sorted(CONTENT))
def test_no_interviewer_prompt_holds_rubric_text_or_a_hint(problem_id: str, tmp_path: Path) -> None:
    problem, rubrics = CONTENT[problem_id]
    model = Recorder()
    parts = _build(tmp_path, model)

    requests = asyncio.run(_prompts(parts, model, problem))

    role = roles_by_problem(parts.roles)[problem_id]
    expected = {
        system_prompt(role),
        STAGE_SYSTEM,
        HINT_DECISION_SYSTEM,
        HINT_ANSWER_SYSTEM,
        listener_system(problem),
    }
    if problem.reference_ranges:
        expected.add(numbers.SYSTEM_PROMPT)
    assert {r.system for r in requests} == expected
    everything = "\n".join(map(_sent, requests))
    for note in (ECHO_NOTE, SPOKEN_NOTE, RETRY_NOTE):
        assert note in everything
    assert _prompt_leaks(requests, problem, list(rubrics.values())) == set()


@pytest.mark.parametrize("problem_id", sorted(CONTENT))
def test_the_browsers_problem_holds_no_rubric_text(problem_id: str, tmp_path: Path) -> None:
    problem, rubrics = CONTENT[problem_id]
    text = _browser_problem(_build(tmp_path, Recorder()), problem)
    assert problem.statement in text
    assert _browser_leaks(text, problem, list(rubrics.values())) == set()


def test_rubric_text_in_any_prompt_is_found(tmp_path: Path) -> None:
    """The check itself: a signal question planted in the statement reaches the reply, listener
    and number prompts, and one in a stage goal reaches the stage prompt."""
    problem, rubrics = CONTENT["shared-case"]
    question = rubrics["senior"].signals[0].question
    model = Recorder()
    parts = _build(tmp_path, model)
    planted = problem.model_copy(
        update={
            "statement": f"{problem.statement} {question}",
            "stages": tuple(
                s.model_copy(update={"goal": f"{s.goal} {question}"}) for s in problem.stages
            ),
        }
    )

    requests = asyncio.run(_prompts(parts, model, planted))

    holding = {r.system for r in requests if _prompt_leaks([r], planted, [rubrics["senior"]])}
    role = roles_by_problem(parts.roles)[planted.id]
    assert holding == {
        system_prompt(role),
        STAGE_SYSTEM,
        listener_system(planted),
        numbers.SYSTEM_PROMPT,
    }


def test_rubric_text_in_the_browsers_problem_is_found(tmp_path: Path) -> None:
    problem, rubrics = CONTENT["shared-case"]
    rubric = rubrics["senior"]
    question = rubric.signals[0].question
    parts = _build(tmp_path, Recorder())
    planted = problem.model_copy(update={"statement": f"{problem.statement} {question}"})
    parts = AppParts(
        service=parts.service,
        problems={**parts.problems, planted.id: planted},
        interviewer=parts.interviewer,
        files=parts.files,
        roles=parts.roles,
    )

    text = _browser_problem(parts, planted)

    assert question in _browser_leaks(text, planted, [rubric])
