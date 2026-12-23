"""A scripted model and helpers to build a turn context, shared by the interviewer tests."""

from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Any

from interviewloop.content_format import load_pair, load_roles, roles_by_problem
from interviewloop.events import Event, NewEvent
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.interviewer.types import TurnContext
from interviewloop.models.base import Completion, ModelRequest, T, Usage
from interviewloop.session import HintTiming, SessionState, state_from_events
from interviewloop.settings import ReplyMode

ROOT = Path(__file__).parents[2]
FOLDERS = {p: ROOT / "content" / "problems" / p for p in ("token-budget", "shared-case")}
PROBLEMS = {p: load_pair(f)[0] for p, f in FOLDERS.items()}
GUARDS = {p: LeakGuard.from_folder(f) for p, f in FOLDERS.items()}
ROLES = roles_by_problem(load_roles(ROOT / "content" / "roles", PROBLEMS))
TIMINGS = {
    "coding": HintTiming(stuck_after_ms=180_000, offer_after_ms=360_000),
    "design": HintTiming(stuck_after_ms=180_000, offer_after_ms=360_000),
}
MIN = 60_000


class ScriptedProvider:
    """Streams scripted replies and answers JSON calls from a queue."""

    spec = "fake:scripted"

    def __init__(
        self,
        replies: Sequence[str | Sequence[str]] = (),
        json_answers: Sequence[Any] = (),
        stages: Sequence[str | Exception] = (),
    ) -> None:
        self.replies = list(replies)
        self.json_answers = list(json_answers)
        self.stream_requests: list[ModelRequest] = []
        self.json_requests: list[ModelRequest] = []
        # The stage call is answered from its own queue. An empty queue means "no move".
        self.stages = list(stages)
        self.stage_requests: list[ModelRequest] = []

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        self.stream_requests.append(request)
        reply = self.replies.pop(0)
        for chunk in [reply] if isinstance(reply, str) else reply:
            yield chunk

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        if schema.__name__ == "StageCall":
            self.stage_requests.append(request)
            stage = self.stages.pop(0) if self.stages else ""
            if isinstance(stage, Exception):
                raise stage
            value = schema.model_validate({"stage": stage})
        else:
            self.json_requests.append(request)
            value = schema.model_validate(self.json_answers.pop(0))
        return Completion(value=value, usage=Usage(input_tokens=1, output_tokens=1), model="fake")


def numbered(events: Sequence[NewEvent]) -> list[Event]:
    return [Event(seq=i, event=e) for i, e in enumerate(events, start=1)]


def context(
    problem_id: str,
    events: Sequence[NewEvent],
    mode: ReplyMode = "checked",
    now_ms: int | None = None,
) -> TurnContext:
    problem = PROBLEMS[problem_id]
    logged = numbered(events)
    now = logged[-1].event.at_ms if now_ms is None else now_ms
    state: SessionState = state_from_events(logged, problem, now)
    return TurnContext(
        session_id="s1",  # type: ignore[arg-type]
        problem=problem,
        events=logged,
        state=state,
        mode=mode,
        elapsed_ms=now,
    )


def interviewer(provider: ScriptedProvider) -> ModelInterviewer:
    return ModelInterviewer(provider, GUARDS, TIMINGS, ROLES)  # type: ignore[arg-type]


async def collect(parts: AsyncIterator[Any]) -> list[Any]:
    return [p async for p in parts]
