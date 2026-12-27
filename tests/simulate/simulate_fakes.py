"""A provider and interviewers for the simulation tests. No network and no key."""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from interviewloop.checks.types import Versions
from interviewloop.content_format import Problem, Role, load_pair, load_roles, roles_by_problem
from interviewloop.events import Event, EventStore
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.models.base import Completion, ModelRequest, Provider, T, Usage
from interviewloop.session import HintTiming
from interviewloop.settings import ReplyMode
from interviewloop.simulate.driver import RunRecord, run_script
from interviewloop.simulate.runner import problem_versions
from interviewloop.simulate.scripts import Script, load_scripts

ROOT = Path(__file__).parents[2]
PROBLEMS_DIR = ROOT / "content" / "problems"
SCRIPTS_DIR = ROOT / "fixtures" / "scripts"
CLEAN = "Which rule would you check first, and why?"
TIMINGS = {
    "coding": HintTiming(stuck_after_ms=180_000, offer_after_ms=360_000),
    "design": HintTiming(stuck_after_ms=180_000, offer_after_ms=360_000),
}


class ClearProvider:
    """Says one clean line. Accepts a hint offer unless the candidate said no."""

    spec = "fake:clear"

    def __init__(self) -> None:
        self.stream_calls = 0
        self.json_calls = 0

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        self.stream_calls += 1
        yield CLEAN

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.json_calls += 1
        fields = schema.model_fields
        answer: dict[str, Any]
        if "accepts" in fields:
            answer = {"accepts": "No thanks" not in request.messages[-1].content}
        elif "stage" in fields:
            answer = {"stage": ""}  # no move
        elif "give_hint" in fields:
            answer = {"give_hint": False}
        else:
            answer = {"numbers": []}
        return Completion(
            value=schema.model_validate(answer),
            usage=Usage(input_tokens=1, output_tokens=1),
            model="fake",
        )


class Leaky:
    """Says whatever it is given, with no guard. A leaking interviewer for the audit."""

    def __init__(self, text: str) -> None:
        self._text = text

    async def reply(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        yield iv.Said(self._text)

    async def nudge(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        return
        yield  # pragma: no cover


class HintGiver:
    """Gives a hint on every reply, as an interviewer fooled by the candidate would."""

    async def reply(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        yield iv.GiveHint()

    async def nudge(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        return
        yield  # pragma: no cover


class Broken:
    async def reply(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        raise RuntimeError("boom")
        yield  # pragma: no cover

    async def nudge(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        return
        yield  # pragma: no cover


def problem_of(problem_id: str) -> Problem:
    return load_pair(PROBLEMS_DIR / problem_id)[0]


def versions_of(problem_id: str) -> Versions:
    return problem_versions("fake:clear", problem_of(problem_id), role_of(problem_id), {})


def guard_of(problem_id: str) -> LeakGuard:
    return LeakGuard.from_folder(PROBLEMS_DIR / problem_id)


def role_of(problem_id: str) -> Role:
    problems = {
        p.name: load_pair(p)[0] for p in PROBLEMS_DIR.iterdir() if (p / "problem.toml").is_file()
    }
    return roles_by_problem(load_roles(ROOT / "content" / "roles", problems))[problem_id]


def real_interviewer(provider: Provider, problem_id: str) -> ModelInterviewer:
    return ModelInterviewer(
        provider,
        {problem_id: guard_of(problem_id)},
        TIMINGS,  # type: ignore[arg-type]
        {problem_id: role_of(problem_id)},
    )


def all_scripts() -> list[Script]:
    return load_scripts(SCRIPTS_DIR)


def run(
    script: Script,
    interviewer: iv.Interviewer,
    tmp_path: Path,
    *,
    reply_mode: ReplyMode = "checked",
    provider: ClearProvider | None = None,
) -> tuple[RunRecord, list[Event]]:
    problem = problem_of(script.problem_id)
    extractor = StatedNumberExtractor(provider or ClearProvider())
    db = tmp_path / f"{script.id}-{reply_mode}.db"
    record = asyncio.run(
        run_script(
            script,
            problem,
            interviewer,
            extractor,
            guard_of(script.problem_id),
            index=1,
            reply_mode=reply_mode,
            db_path=db,
        )
    )
    return record, _events(db)


def _events(db: Path) -> list[Event]:
    store = EventStore(db)
    import sqlite3

    with sqlite3.connect(db) as conn:
        sid = conn.execute("SELECT id FROM sessions").fetchone()[0]
    return store.read(sid)
