"""The interviewer that talks to a model.

For each candidate turn it first settles whether a hint is due, which code and two small model
calls decide. If not, it writes a reply and checks it for leaks before the candidate sees it.
"""

import asyncio
import logging
import re
from collections.abc import AsyncIterator, Mapping

from interviewloop.content_format.models import InterviewType, Role
from interviewloop.events import CodeSnapshot, Diagram, Event, Turn, apply_corrections
from interviewloop.interviewer.hints import (
    given_levels,
    hint_available,
    stuck_facts,
)
from interviewloop.interviewer.leak import WINDOW, Leak, LeakGuard
from interviewloop.interviewer.prompt import (
    HintAnswer,
    HintDecision,
    StageCall,
    build_answer_request,
    build_decision_request,
    build_reply_request,
    build_stage_request,
    scene_labels,
)
from interviewloop.interviewer.types import (
    Delta,
    EnterStage,
    GiveHint,
    OfferHint,
    ReplyPart,
    Said,
    TurnContext,
    Withheld,
)
from interviewloop.models.base import ModelRequest, Provider, ProviderError
from interviewloop.session import HintTiming, state_from_events

logger = logging.getLogger(__name__)

# The model sometimes writes its own reasoning ("The candidate gave a number...") into the reply.
NARRATION = re.compile(
    r"\bthe candidate\b|\b(?:the|this) stage goal\b|\bper the (?:stage|system|instructions)\b"
    r"|\bI should (?:not|gently|decline|ask|keep|steer|check)\b",
    re.IGNORECASE,
)

_HOLD_BACK_WORDS = WINDOW + 1


class EmptyReply(Exception):
    """The model returned nothing."""


def _candidate_texts(events: list[Event]) -> list[str]:
    texts: list[str] = []
    for item in apply_corrections(events):
        body = item.event
        if isinstance(body, Turn) and body.speaker == "candidate":
            texts.append(body.text)
        elif isinstance(body, CodeSnapshot):
            texts.append(body.code)
        elif isinstance(body, Diagram):
            texts.extend(scene_labels(body.scene))
    return texts


def _safe_end(text: str) -> int:
    """Where the text can be shown now. The last few words wait, in case a leak completes."""
    starts = [m.start() for m in re.finditer(r"\S+", text)]
    return starts[-_HOLD_BACK_WORDS] if len(starts) >= _HOLD_BACK_WORDS else 0


class ModelInterviewer:
    def __init__(
        self,
        provider: Provider,
        guards: Mapping[str, LeakGuard],
        timings: Mapping[InterviewType, HintTiming],
        roles: Mapping[str, Role],
    ) -> None:
        """`guards` and `roles` are by problem id, and every guarded problem needs a role."""
        missing = sorted(set(guards) - set(roles))
        if missing:
            raise ValueError(f"no role for problem {', '.join(missing)}")
        self._provider = provider
        self._guards = guards
        self._timings = timings
        self._roles = roles

    async def reply(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        turn = ctx.events[-1]
        if not (isinstance(turn.event, Turn) and turn.event.speaker == "candidate"):
            raise ValueError("the last event must be the candidate's turn")
        # Asked at the same time as the answer, so the candidate does not wait for it. The answer's
        # private note can lag one turn behind. The stage is still recorded before the answer.
        stage = asyncio.create_task(self._stage_reached(ctx))
        recorded = False
        try:
            async for part in self._answer(ctx, turn.event):
                if not recorded and not isinstance(part, Delta):
                    recorded = True
                    reached = await stage
                    if reached is not None:
                        yield EnterStage(reached)
                yield part
        finally:
            stage.cancel()

    async def _answer(self, ctx: TurnContext, turn: Turn) -> AsyncIterator[ReplyPart]:
        before = ctx.events[:-1]
        at_ms = turn.at_ms

        # An offer is answered by this turn. The state before the turn knows if one was open.
        prior = state_from_events(before, ctx.problem, at_ms)
        if prior.hint_offer_open:
            answer = await self._provider.complete_json(
                build_answer_request(ctx.events), HintAnswer
            )
            if answer.value.accepts and hint_available(ctx.problem, before, at_ms, spaced=False):
                yield GiveHint()
                return
        else:
            facts = stuck_facts(before, at_ms, turn.text)
            timing = self._timings[ctx.problem.interview_type]
            if facts.seems_stuck(timing) and hint_available(ctx.problem, before, at_ms):
                decision = await self._provider.complete_json(
                    build_decision_request(ctx.events, facts), HintDecision
                )
                if decision.value.give_hint:
                    yield GiveHint()
                    return

        async for part in self._say(ctx):
            yield part

    async def _stage_reached(self, ctx: TurnContext) -> str | None:
        """A later stage the candidate's turn has moved the conversation into, or None."""
        ids = [s.id for s in ctx.problem.stages]
        current = ctx.state.stage
        if current is None or current not in ids or current == ids[-1]:
            return None
        try:
            call = await self._provider.complete_json(
                build_stage_request(ctx.problem, ctx.events, current), StageCall
            )
        except ProviderError as exc:
            logger.warning(
                "stage call failed session_id=%s type=%s", ctx.session_id, type(exc).__name__
            )
            return None
        later = ids[ids.index(current) + 1 :]
        return call.value.stage if call.value.stage in later else None

    async def nudge(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        """The candidate has been quiet. Offer a hint, once, if the time has come."""
        timing = self._timings[ctx.problem.interview_type]
        state = ctx.state
        if state.ended or timing.offer_after_ms <= 0 or state.hint_offer_open:
            return
        if state.stuck_for_ms < timing.offer_after_ms:
            return
        since_offer = (
            None if state.last_offer_at_ms is None else ctx.elapsed_ms - state.last_offer_at_ms
        )
        if since_offer is not None and since_offer < timing.offer_after_ms:
            return
        if not hint_available(ctx.problem, ctx.events, ctx.elapsed_ms):
            return
        yield OfferHint()

    async def _say(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        guard = self._guards[ctx.problem.id]
        candidate = _candidate_texts(ctx.events)
        given = given_levels(ctx.events)

        def request(retry: bool = False) -> ModelRequest:
            return build_reply_request(
                ctx.problem,
                self._roles[ctx.problem.id],
                ctx.events,
                ctx.state.stage,
                ctx.elapsed_ms,
                retry=retry,
                spoken=ctx.spoken,
            )

        def leaks_in(text: str) -> list[Leak]:
            found = guard.findings(text, candidate, given)
            return found or ([Leak("narration")] if NARRATION.search(text) else [])

        if ctx.mode == "checked":
            leaks: list[Leak] = []
            for attempt in (0, 1):
                text = await self._collect(request(retry=attempt == 1))
                leaks = leaks_in(text)
                if not leaks:
                    yield Said(text)
                    return
                logger.info("reply withheld session_id=%s kind=%s", ctx.session_id, leaks[0].kind)
            yield Withheld(leaks[0].reason)
            return

        for attempt in (0, 1):
            seen = ""
            shown = 0
            stopped: list[Leak] = []
            async for chunk in self._provider.stream_text(request(retry=attempt == 1)):
                seen += chunk
                stopped = leaks_in(seen)
                if stopped:
                    break
                end = _safe_end(seen)
                if end > shown:
                    yield Delta(seen[shown:end])
                    shown = end
            if not stopped:
                break
            logger.info("stream stopped session_id=%s kind=%s", ctx.session_id, stopped[0].kind)
            # Nothing shown yet, so the reply can be asked for again, as in checked mode.
            if shown or attempt == 1:
                yield Withheld(stopped[0].reason)
                return
        text = seen.strip()
        if not text:
            raise EmptyReply
        if shown < len(seen):
            yield Delta(seen[shown:])
        yield Said(text)

    async def _collect(self, request: ModelRequest) -> str:
        parts: list[str] = []
        async for chunk in self._provider.stream_text(request):
            parts.append(chunk)
        text = "".join(parts).strip()
        if not text:
            raise EmptyReply
        return text
