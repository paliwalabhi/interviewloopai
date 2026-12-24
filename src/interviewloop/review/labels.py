"""Label a session without knowing what was planted in it.

A labeller gets the evaluator's own prompt for one scoring run, and its quotes are checked the same
way, so it sees what a scoring model sees and nothing else.
"""

from dataclasses import dataclass

from interviewloop.content_format import Rubric
from interviewloop.evaluator.computed import merge_computed
from interviewloop.evaluator.evaluate import MAX_OUTPUT_TOKENS, retry_message
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import Finding, RunFindings
from interviewloop.evaluator.prompt import SYSTEM_PROMPT, build_user_message
from interviewloop.evaluator.quotes import check_quotes
from interviewloop.evaluator.schema import findings_model, to_findings
from interviewloop.evaluator.stages import apply_stage_rule
from interviewloop.events import Event
from interviewloop.models.base import ChatMessage, InvalidModelOutput, ModelRequest, Provider
from interviewloop.review.plans import Answer


@dataclass(frozen=True)
class Unlabelled:
    """The model's answer failed twice. It holds why, and never a label."""

    reasons: tuple[str, ...]


async def blind_label(
    provider: Provider, rubric: Rubric, events: list[Event], facts: Facts
) -> RunFindings | Unlabelled:
    """One labelling, with one more try. A provider error other than a bad reply is raised."""
    first = build_user_message(rubric, facts, events)
    schema = findings_model(rubric)
    message = first
    problems: list[str] = []
    for _ in range(2):
        request = ModelRequest(
            system=SYSTEM_PROMPT,
            messages=[ChatMessage(role="user", content=message)],
            max_output_tokens=MAX_OUTPUT_TOKENS,
            effort="medium",
        )
        try:
            completion = await provider.complete_json(request, schema)
            findings = to_findings(completion.value)
        except InvalidModelOutput as exc:
            problems = [f"the model's answer was not valid: {m}" for m in exc.errors] or [
                "the model's answer was not valid"
            ]
        else:
            findings = apply_stage_rule(merge_computed(findings, rubric, facts), rubric, facts)
            problems = [f"{e.where} seq {e.seq}: {e.kind}" for e in check_quotes(findings, events)]
            if not problems:
                return findings
        message = retry_message(first, problems)
    return Unlabelled(tuple(problems))


def decide(planned: Answer, verifier: Finding, third: Finding | None) -> Finding | None:
    """Two of the three answers decide: the plan, the verifier and, when those two differ, a third.
    With no two alike there is no label."""
    if verifier.answer == planned:
        return verifier
    if third is not None and third.answer in (planned, verifier.answer):
        return third
    return None
