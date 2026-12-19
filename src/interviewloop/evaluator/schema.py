"""The reply schema for one rubric, shaped so a provider can enforce it.

A plain ``dict`` of signals cannot be enforced by a provider's structured output mode, and a
union per signal makes the grammar too large. So the wire shape has one required property per
signal id, and every signal has the same three fields. ``to_findings`` turns it into the checked
``RunFindings`` union, and rejects a combination such as ``present`` with no evidence."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError, create_model

from interviewloop.content_format import Rubric
from interviewloop.evaluator.findings import (
    Absent,
    Evidence,
    Finding,
    NotAssessed,
    Present,
    RunFindings,
    Strength,
)
from interviewloop.models.base import InvalidModelOutput

_STRICT = ConfigDict(extra="forbid")


class WireFinding(BaseModel):
    """One signal's answer. Unused fields are an empty list or an empty string."""

    model_config = _STRICT

    # The order is the order the model writes them: evidence first, then the answer.
    evidence: tuple[Evidence, ...]
    reason: str
    answer: Literal["present", "absent", "not_assessed"]


def findings_model(rubric: Rubric) -> type[BaseModel]:
    signals = create_model(  # type: ignore[call-overload]
        "Signals",
        __config__=_STRICT,
        **{s.id: (WireFinding, ...) for s in rubric.signals if s.computed is None},
    )
    model: type[BaseModel] = create_model(
        "RubricFindings",
        __config__=_STRICT,
        signals=(signals, ...),
        unscored_strengths=(tuple[Strength, ...], ()),
    )
    return model


def _finding(signal_id: str, wire: WireFinding) -> Finding:
    try:
        if wire.answer == "present":
            return Present(answer="present", evidence=wire.evidence)
        if wire.answer == "absent":
            return Absent(answer="absent", reason=wire.reason)
    except ValidationError as exc:
        problem = exc.errors(include_url=False)[0]["msg"]
        raise InvalidModelOutput(
            "model output did not fit the schema", (f"signals.{signal_id}: {problem}",)
        ) from None
    return NotAssessed(answer="not_assessed")


def to_findings(reply: BaseModel) -> RunFindings:
    data: dict[str, Any] = reply.model_dump()
    signals = {
        sid: _finding(sid, WireFinding.model_validate(w)) for sid, w in data["signals"].items()
    }
    return RunFindings(
        signals=signals,
        unscored_strengths=tuple(Strength.model_validate(s) for s in data["unscored_strengths"]),
    )


def to_wire(findings: RunFindings, rubric: Rubric | None = None) -> dict[str, Any]:
    """The reply a model would send for these findings. Used by test fakes."""
    skipped = {s.id for s in rubric.signals if s.computed} if rubric is not None else set()
    signals: dict[str, Any] = {}
    for sid, finding in findings.signals.items():
        if sid in skipped:
            continue
        if isinstance(finding, Present):
            signals[sid] = {
                "answer": "present",
                "evidence": [e.model_dump() for e in finding.evidence],
                "reason": "",
            }
        elif isinstance(finding, Absent):
            signals[sid] = {"answer": "absent", "evidence": [], "reason": finding.reason}
        else:
            signals[sid] = {"answer": "not_assessed", "evidence": [], "reason": ""}
    return {
        "signals": signals,
        "unscored_strengths": [s.model_dump() for s in findings.unscored_strengths],
    }
