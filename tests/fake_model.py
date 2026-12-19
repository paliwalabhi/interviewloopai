"""A scripted model for the evaluator tests. No network and no key."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import NamedTuple

from pydantic import ValidationError

from interviewloop.content_format import Problem, Rubric, load_pair
from interviewloop.evaluator.facts import Facts, compute_facts
from interviewloop.evaluator.findings import RunFindings
from interviewloop.evaluator.schema import to_wire
from interviewloop.evaluator.session_file import load_session_file
from interviewloop.events import Event, SessionMeta
from interviewloop.models.base import Completion, InvalidModelOutput, ModelRequest, T, Usage

FIXTURES = Path(__file__).parent / "evaluator" / "fixtures"
PROBLEM_DIR = FIXTURES / "problem"
SESSION_FILE = FIXTURES / "session.json"


class FakeModel:
    """Returns its replies in order, and raises any that are exceptions."""

    spec = "fake:model"

    def __init__(self, *replies: RunFindings | Exception) -> None:
        self.replies = list(replies)
        self.requests: list[ModelRequest] = []
        # Set it when the rubric has computed signals, so the fake leaves them out of its replies.
        self.rubric: Rubric | None = None

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        try:
            value = schema.model_validate(to_wire(reply, self.rubric))
        except ValidationError as exc:
            errors = tuple(
                f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
            )
            raise InvalidModelOutput("model output did not fit the schema", errors) from None
        return Completion(
            value=value, usage=Usage(input_tokens=100, output_tokens=50), model="fake-model"
        )

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover


class Fixture(NamedTuple):
    meta: SessionMeta
    events: list[Event]
    problem: Problem
    rubric: Rubric
    facts: Facts
    findings: RunFindings


def load_fixture() -> Fixture:
    meta, events = load_session_file(SESSION_FILE)
    problem, rubric = load_pair(PROBLEM_DIR)
    findings = RunFindings.model_validate_json((FIXTURES / "findings.json").read_text("utf-8"))
    return Fixture(meta, events, problem, rubric, compute_facts(events, problem), findings)


def with_quote(findings: RunFindings, signal_id: str, quote: str) -> RunFindings:
    """The same findings, with one quote replaced."""
    data = findings.model_dump()
    data["signals"][signal_id]["evidence"][0]["quote"] = quote
    return RunFindings.model_validate(data)
