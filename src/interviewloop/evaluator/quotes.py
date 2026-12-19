"""Check that every quote is the candidate's own words, at the event it names."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from interviewloop.evaluator.findings import Evidence, RunFindings
from interviewloop.events import CodeSnapshot, Diagram, Event, NewEvent, Turn

MIN_QUOTE_CHARS = 10

QuoteErrorKind = Literal["unknown_event", "not_candidate", "too_short", "not_found"]


class QuoteError(BaseModel):
    model_config = ConfigDict(frozen=True)

    where: str
    seq: int
    kind: QuoteErrorKind
    quote: str


def normalize(text: str) -> str:
    """Collapse every run of whitespace to one space."""
    return " ".join(text.split())


def _diagram_text(value: object) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "text" and isinstance(item, str):
                found.append(item)
            else:
                found.extend(_diagram_text(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_diagram_text(item))
    return found


def event_text(event: NewEvent) -> str | None:
    """The text a quote may come from, or None if the candidate did not write the event."""
    if isinstance(event, Turn):
        return event.text if event.speaker == "candidate" else None
    if isinstance(event, CodeSnapshot):
        return event.code
    if isinstance(event, Diagram):
        return "\n".join(_diagram_text(event.scene))
    return None


def _check_one(where: str, evidence: Evidence, by_seq: dict[int, Event]) -> QuoteError | None:
    def error(kind: QuoteErrorKind) -> QuoteError:
        return QuoteError(where=where, seq=evidence.seq, kind=kind, quote=evidence.quote)

    event = by_seq.get(evidence.seq)
    if event is None:
        return error("unknown_event")
    text = event_text(event.event)
    if text is None:
        return error("not_candidate")
    quote = normalize(evidence.quote)
    if len(quote) < MIN_QUOTE_CHARS:
        return error("too_short")
    if quote not in normalize(text):
        return error("not_found")
    return None


def check_quotes(findings: RunFindings, events: list[Event]) -> list[QuoteError]:
    by_seq = {e.seq: e for e in events}
    errors: list[QuoteError] = []
    for signal_id, finding in findings.signals.items():
        if finding.answer != "present" or finding.computed:
            continue
        for item in finding.evidence:
            err = _check_one(f"signals.{signal_id}", item, by_seq)
            if err is not None:
                errors.append(err)
    for i, strength in enumerate(findings.unscored_strengths):
        for item in strength.evidence:
            err = _check_one(f"unscored_strengths.{i}", item, by_seq)
            if err is not None:
                errors.append(err)
    return errors
