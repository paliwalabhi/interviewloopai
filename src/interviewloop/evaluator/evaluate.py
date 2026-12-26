"""Run the evaluator three times and check every answer. A failed run is never a score."""

import asyncio
import logging
from typing import Literal

from pydantic import BaseModel, ConfigDict

from interviewloop.content_format import Rubric
from interviewloop.evaluator.combine import DimensionOutcome, combine
from interviewloop.evaluator.computed import merge_computed
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import RunFindings, rubric_mismatches
from interviewloop.evaluator.levels import RunResult, score_run
from interviewloop.evaluator.prompt import SYSTEM_PROMPT, build_user_message, prompt_hash
from interviewloop.evaluator.quotes import QuoteError, check_quotes
from interviewloop.evaluator.schema import findings_model, to_findings
from interviewloop.evaluator.stages import apply_stage_rule
from interviewloop.events import Event
from interviewloop.models.base import (
    ChatMessage,
    InvalidModelOutput,
    ModelRequest,
    Provider,
    ProviderError,
    Usage,
)
from interviewloop.models.retry import Sleep

logger = logging.getLogger(__name__)

RUNS = 3
MAX_OUTPUT_TOKENS = 8000


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CheckedRun(_Frozen):
    """One run whose findings passed every check."""

    findings: RunFindings
    result: RunResult


class KeptDimension(_Frozen):
    id: str
    name: str


class KeptSignal(_Frozen):
    id: str
    dimension: str
    question: str


class KeptRubric(_Frozen):
    """The part of a rubric a scorecard shows. It is its own shape and not a `Rubric`, so a later
    change to the rubric format cannot stop a stored evaluation from loading."""

    id: str
    dimensions: tuple[KeptDimension, ...]
    signals: tuple[KeptSignal, ...]
    # Whether a low hidden test pass rate could cap a level.
    hidden_test_cap: bool


def keep_rubric(rubric: Rubric) -> KeptRubric:
    return KeptRubric(
        id=rubric.id,
        dimensions=tuple(KeptDimension(id=d.id, name=d.name) for d in rubric.dimensions),
        signals=tuple(
            KeptSignal(id=s.id, dimension=s.dimension, question=s.question) for s in rubric.signals
        ),
        hidden_test_cap=any(c.hidden_pass_rate_below is not None for c in rubric.caps),
    )


class Evaluated(_Frozen):
    status: Literal["evaluated"] = "evaluated"
    runs: tuple[CheckedRun, CheckedRun, CheckedRun]
    outcomes: tuple[DimensionOutcome, ...]
    facts: Facts
    usage: Usage
    calls: int
    models: tuple[str, ...]
    rubric_version: str
    prompt_hash: str
    # None for an evaluation stored before the rubric was kept with it.
    rubric: KeptRubric | None = None


class Failed(_Frozen):
    """It holds the run that failed and why. It never holds a score."""

    status: Literal["failed"] = "failed"
    run: int
    reasons: tuple[str, ...]
    usage: Usage
    calls: int


class QuestionEvaluated(_Frozen):
    """One question of a session with several, scored on its own events with its own rubric."""

    index: int  # from 0
    problem_id: str
    # None for a question the session never reached, which no model is asked about.
    evaluation: Evaluated | None


class QuestionsEvaluated(_Frozen):
    """A session with several questions, every one of them evaluated. If any question's
    evaluation fails, the whole evaluation is a `Failed`, so a partial result is never a score."""

    status: Literal["evaluated"] = "evaluated"
    questions: tuple[QuestionEvaluated, ...]
    usage: Usage
    calls: int
    models: tuple[str, ...]


Evaluation = Evaluated | Failed
# What is stored for a session: one evaluation, or one for each of its questions.
SessionEvaluation = Evaluated | QuestionsEvaluated | Failed


def _quote_problems(errors: list[QuoteError]) -> list[str]:
    return [f"{e.where} seq {e.seq}: {e.kind}" for e in errors]


def retry_message(first: str, problems: list[str]) -> str:
    listed = "\n".join(f"- {p}" for p in problems)
    return (
        f"{first}\nYour previous answer had these problems. Quote only candidate text, copied "
        'exactly from the event you name. Every "present" answer needs at least one quote and '
        'every "absent" answer needs a reason. If you cannot quote anything that shows a signal, '
        'answer "absent". A quote from a drawing is only the part labels, copied in the order '
        "listed and separated by single spaces, without the word Parts or the quotation marks. "
        "not_candidate means the event is not the candidate's own words, such as a stated number "
        "or a test run. too_short means the quote is under the minimum length, so quote the next "
        "line too. not_found means the quote is not an exact copy of that event's text. "
        "Fix them or change the answer:\n"
        f"{listed}\n"
    )


async def evaluate(
    provider: Provider,
    rubric: Rubric,
    events: list[Event],
    facts: Facts,
    *,
    effort: Literal["low", "medium", "high"] | None = "medium",
    pace_seconds: float = 0.0,
    sleep: Sleep = asyncio.sleep,
) -> Evaluation:
    first_message = build_user_message(rubric, facts, events)
    schema = findings_model(rubric)
    checked: list[CheckedRun] = []
    calls = 0
    tokens_in = tokens_out = 0
    models: list[str] = []

    def failed(run: int, reasons: list[str]) -> Failed:
        return Failed(
            run=run,
            reasons=tuple(reasons),
            usage=Usage(input_tokens=tokens_in, output_tokens=tokens_out),
            calls=calls,
        )

    for run in range(1, RUNS + 1):
        message = first_message
        findings: RunFindings | None = None
        problems: list[str] = []
        for attempt in (1, 2):
            if calls and pace_seconds > 0:
                await sleep(pace_seconds)
            request = ModelRequest(
                system=SYSTEM_PROMPT,
                messages=[ChatMessage(role="user", content=message)],
                max_output_tokens=MAX_OUTPUT_TOKENS,
                effort=effort,
            )
            calls += 1
            try:
                completion = await provider.complete_json(request, schema)
            except InvalidModelOutput as exc:
                # The answer did not fit the schema, for example "present" with no quote. The
                # model gets one more try, as it does for an answer that fails our other checks.
                problems = [f"the model's answer was not valid: {m}" for m in exc.errors] or [
                    "the model's answer was not valid"
                ]
                findings = None
                logger.warning(
                    "self-check failed: run=%d attempt=%d count=%d", run, attempt, len(problems)
                )
                message = retry_message(first_message, problems)
                continue
            except ProviderError as exc:
                return failed(run, [f"model call failed: {type(exc).__name__}"])
            tokens_in += completion.usage.input_tokens
            tokens_out += completion.usage.output_tokens
            if completion.model not in models:
                models.append(completion.model)
            try:
                findings = to_findings(completion.value)
            except InvalidModelOutput as exc:
                # An empty reason, or "present" with no quote. The model gets one more try.
                findings = None
                problems = [f"the model's answer was not valid: {m}" for m in exc.errors]
            else:
                findings = merge_computed(findings, rubric, facts)
                mismatches = rubric_mismatches(findings, rubric)
                if mismatches:
                    return failed(run, mismatches)
                findings = apply_stage_rule(findings, rubric, facts)
                problems = _quote_problems(check_quotes(findings, events))
            if not problems:
                break
            logger.warning(
                "self-check failed: run=%d attempt=%d count=%d", run, attempt, len(problems)
            )
            message = retry_message(first_message, problems)
        if problems or findings is None:
            return failed(run, problems)
        checked.append(CheckedRun(findings=findings, result=score_run(rubric, findings, facts)))

    runs = (checked[0], checked[1], checked[2])
    return Evaluated(
        runs=runs,
        outcomes=combine([r.result for r in runs]),
        facts=facts,
        usage=Usage(input_tokens=tokens_in, output_tokens=tokens_out),
        calls=calls,
        models=tuple(models),
        rubric_version=rubric.version,
        prompt_hash=prompt_hash(rubric),
        rubric=keep_rubric(rubric),
    )
