"""Run an evaluation in the background and store the result. A failure is stored as failed."""

import asyncio
import logging
from collections.abc import Callable, Mapping
from contextlib import AbstractAsyncContextManager

from interviewloop.content_format import JobLevel, Problem, Rubric
from interviewloop.evaluator.evaluate import Evaluation, Failed, evaluate
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.store import EvaluationStore
from interviewloop.events import Event
from interviewloop.models.base import Provider, Usage, parse_spec
from interviewloop.session import Clock, awaited_hidden_run

logger = logging.getLogger(__name__)

# A free tier allows a few requests a minute, so calls to one wait between each other.
FREE_TIER_PACE_SECONDS = 4.0
FREE_PROVIDERS = ("gemini", "groq")
# How long scoring waits for the browser to run the hidden tests after the interview ends.
HIDDEN_WAIT_SECONDS = 60.0
_HIDDEN_POLL_SECONDS = 0.5

ProviderSource = Callable[[str], AbstractAsyncContextManager[Provider]]


def pace_for(spec: str) -> float:
    return FREE_TIER_PACE_SECONDS if parse_spec(spec)[0] in FREE_PROVIDERS else 0.0


class Scoring:
    """Everything the API needs to score a session. One evaluation runs at a time per session."""

    def __init__(
        self,
        store: EvaluationStore,
        rubrics: Mapping[str, Mapping[JobLevel, Rubric]],
        source: ProviderSource,
        default_model: str,
        clock: Clock,
        hidden_wait_seconds: float = HIDDEN_WAIT_SECONDS,
    ) -> None:
        self.store = store
        self.default_model = default_model
        self._rubrics = rubrics
        self._source = source
        self._clock = clock
        self._hidden_wait_seconds = hidden_wait_seconds
        self._running: dict[str, asyncio.Task[None]] = {}

    def now_ms(self) -> int:
        return self._clock.now_ms()

    def is_running(self, session_id: str) -> bool:
        return session_id in self._running

    def rubric(self, problem_id: str, job_level: JobLevel = "senior") -> Rubric:
        """The rubric a session of this problem and job level is scored with."""
        return self._rubrics[problem_id][job_level]

    def start(
        self,
        session_id: str,
        spec: str,
        events: list[Event],
        problem: Problem,
        *,
        job_level: JobLevel = "senior",
        only_if_none_stored: bool = False,
        reload: Callable[[], list[Event]] | None = None,
    ) -> bool:
        """Start an evaluation. Call it from the event loop. False when one already runs, or when
        ``only_if_none_stored`` is set and the session already has an evaluation. With ``reload``,
        it first waits for a hidden run the log does not hold yet."""
        if session_id in self._running:
            return False
        if only_if_none_stored and self.store.count(session_id) > 0:
            return False
        rubric = self.rubric(problem.id, job_level)
        task = asyncio.create_task(self._run(session_id, spec, events, problem, rubric, reload))
        self._running[session_id] = task
        return True

    async def _with_hidden_run(
        self,
        session_id: str,
        events: list[Event],
        problem: Problem,
        reload: Callable[[], list[Event]],
    ) -> list[Event]:
        """The log once it holds the hidden run on the last code, or as it is after the wait."""
        loop = asyncio.get_running_loop()
        give_up = loop.time() + self._hidden_wait_seconds
        while awaited_hidden_run(events, problem) is not None:
            if loop.time() >= give_up:
                logger.warning("scoring without the hidden run session_id=%s", session_id)
                break
            await asyncio.sleep(_HIDDEN_POLL_SECONDS)
            events = reload()
        return events

    async def _run(
        self,
        session_id: str,
        spec: str,
        events: list[Event],
        problem: Problem,
        rubric: Rubric,
        reload: Callable[[], list[Event]] | None,
    ) -> None:
        try:
            if reload is not None:
                events = await self._with_hidden_run(session_id, events, problem, reload)
            evaluation = await self._evaluate(session_id, spec, events, problem, rubric)
            self.store.add(session_id, spec, self._clock.now_ms(), evaluation)
            logger.info(
                "evaluation stored session_id=%s status=%s calls=%d",
                session_id,
                evaluation.status,
                evaluation.calls,
            )
        finally:
            del self._running[session_id]

    async def _evaluate(
        self, session_id: str, spec: str, events: list[Event], problem: Problem, rubric: Rubric
    ) -> Evaluation:
        try:
            facts = compute_facts(events, problem)
            async with self._source(spec) as provider:
                return await evaluate(
                    provider,
                    rubric,
                    events,
                    facts,
                    pace_seconds=pace_for(spec),
                )
        except Exception as exc:
            # Any other error becomes a stored failure. It is never a score.
            logger.error("evaluation errored session_id=%s type=%s", session_id, type(exc).__name__)
            reason = f"the evaluation could not run: {type(exc).__name__}"
            return Failed(
                run=0, reasons=(reason,), usage=Usage(input_tokens=0, output_tokens=0), calls=0
            )
