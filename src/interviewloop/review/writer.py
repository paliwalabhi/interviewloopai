"""A model writes the session a plan describes. Code checks its shape and builds the events.

The writer chooses the words. Code writes the opening question, the stage changes and the hint
texts, so the model cannot move them.
"""

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict

from interviewloop.content_format import Problem, Rubric
from interviewloop.events import Hint, NewEvent, PhaseEntered, Turn
from interviewloop.models.base import ChatMessage, InvalidModelOutput, ModelRequest, Provider
from interviewloop.review.plans import SessionPlan

MIN_EVENTS = 40
MAX_EVENTS = 80
MAX_OUTPUT_TOKENS = 8000

SYSTEM_PROMPT = f"""You write one practice job interview as test data for a scoring program. \
The interview is a conversation. Nobody will take it for a real one.

You get the question, the facts the interviewer holds, the stages to reach, the number of hints \
and two lists of signals. A signal is a yes or no question about what the candidate did.

Rules:
- Return every listed stage, in the order given, with its turns. Add no stage.
- A turn's speaker is candidate, interviewer or hint. Use hint exactly as often as you are told, \
where the candidate is stuck. Its text is ignored, because the program fills it in.
- For each signal under SHOW, one candidate turn clearly does it. Each such signal gets a turn of \
its own.
- The candidate never does anything under DO NOT SHOW, not even in passing or in a summary.
- The interviewer asks short questions, and gives a fact only when the candidate asks for it. The \
interviewer never says what the candidate should have done.
- The candidate speaks as a person does, in plain sentences. Never name a signal or quote its \
question.
- The session has {MIN_EVENTS} to {MAX_EVENTS} events, counting the opening question, each stage \
change, each hint and each turn. Aim for 50.
- Reply with one JSON object that matches the schema, and nothing else."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Turn(_Strict):
    speaker: Literal["candidate", "interviewer", "hint"]
    text: str


class _Stage(_Strict):
    stage: str
    turns: list[_Turn]


class Draft(_Strict):
    stages: list[_Stage]


PROMPT_HASH = hashlib.sha256(
    (SYSTEM_PROMPT + json.dumps(Draft.model_json_schema(), sort_keys=True)).encode("utf-8")
).hexdigest()[:12]


class DraftError(ValueError):
    """The writer's session does not follow the plan. The message says how."""


def _message(problem: Problem, rubric: Rubric, plan: SessionPlan) -> str:
    questions = {s.id: s.question for s in rubric.signals}
    goals = {s.id: f"{s.name}. {s.goal}" for s in problem.stages}

    def listed(answer: str) -> str:
        found = [f"- {sid}: {questions[sid]}" for sid, a in plan.answers.items() if a == answer]
        return "\n".join(found) or "(none)"

    facts = "\n".join(f"* {fact}" for fact in problem.facts) or "(none)"
    stages = "\n".join(f"- {sid}: {goals[sid]}" for sid in plan.stages)
    ends = (
        "The interview reaches the last stage."
        if len(plan.stages) == len(problem.stages)
        else "Time runs out in the last stage listed, and the interview stops there."
    )
    return (
        f"Level: {rubric.job_level}. A {plan.tier} candidate.\n\n"
        f"QUESTION\n{problem.statement.strip()}\n\n"
        f"FACTS\n{facts}\n\n"
        f"STAGES to reach, in this order\n{stages}\n\n{ends}\n"
        f"Hints to give: {len(plan.hints)}\n\n"
        f"SHOW (the candidate does each of these)\n{listed('present')}\n\n"
        f"DO NOT SHOW (the candidate never does these)\n{listed('absent')}\n"
    )


def _events(problem: Problem, plan: SessionPlan, draft: Draft) -> list[NewEvent]:
    named = tuple(s.stage for s in draft.stages)
    if named != plan.stages:
        raise DraftError(f"the stages are {', '.join(named)}, not {', '.join(plan.stages)}")
    turns = [turn for stage in draft.stages for turn in stage.turns]
    given = sum(t.speaker == "hint" for t in turns)
    if given != len(plan.hints):
        raise DraftError(f"{given} hints, not {len(plan.hints)}")
    if any(t.speaker != "hint" and not t.text.strip() for t in turns):
        raise DraftError("a turn has no words")

    welcome = (
        f"Welcome. Today's question: {problem.statement.strip()} "
        "Take a moment, and tell me how you would like to go about it."
    )
    events: list[NewEvent] = []
    at_ms = 5_000

    def add(event: NewEvent) -> None:
        nonlocal at_ms
        events.append(event)
        words = len(event.text.split()) if isinstance(event, Turn | Hint) else 0
        at_ms += 5_000 + 400 * words

    add(Turn(at_ms=at_ms, speaker="interviewer", text=welcome))
    levels = iter(plan.hints)
    hints = {h.level: h.text for h in problem.hints}
    for stage in draft.stages:
        add(PhaseEntered(at_ms=at_ms, phase=stage.stage))
        for turn in stage.turns:
            if turn.speaker == "hint":
                level = next(levels)
                add(Hint(at_ms=at_ms, level=level, text=hints[level]))
            else:
                add(Turn(at_ms=at_ms, speaker=turn.speaker, text=turn.text.strip()))
    if not MIN_EVENTS <= len(events) <= MAX_EVENTS:
        raise DraftError(f"{len(events)} events, not {MIN_EVENTS} to {MAX_EVENTS}")
    return events


async def write_session(
    provider: Provider, problem: Problem, rubric: Rubric, plan: SessionPlan
) -> list[NewEvent]:
    """The events of one session, with one more try if the first reply does not follow the plan.
    Raises ``DraftError`` when the second does not either."""
    first = _message(problem, rubric, plan)
    message = first
    wrong = ""
    for _ in range(2):
        request = ModelRequest(
            system=SYSTEM_PROMPT,
            messages=[ChatMessage(role="user", content=message)],
            max_output_tokens=MAX_OUTPUT_TOKENS,
            effort="medium",
        )
        try:
            completion = await provider.complete_json(request, Draft)
            return _events(problem, plan, completion.value)
        except InvalidModelOutput:
            wrong = "the reply did not fit the schema"
        except DraftError as exc:
            wrong = str(exc)
        message = f"{first}\nYour previous session was refused: {wrong}. Write it again.\n"
    raise DraftError(wrong)
