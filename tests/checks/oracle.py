"""Fake models for the check tests: one that answers from the hand labels, and saboteurs."""

import random
import re
from collections.abc import AsyncIterator
from typing import Literal

from interviewloop.checks.types import Case, Context
from interviewloop.evaluator.findings import (
    Absent,
    Evidence,
    Finding,
    NotAssessed,
    Present,
    RunFindings,
)
from interviewloop.evaluator.quotes import normalize
from interviewloop.evaluator.schema import to_wire
from interviewloop.models.base import Completion, ModelRequest, T, Usage

_TURN = re.compile(r'<event seq="(\d+)" by="candidate" kind="turn"[^>]*>(.*?)</event>', re.DOTALL)


def candidate_turns(message: str) -> list[tuple[int, str]]:
    return [(int(m.group(1)), m.group(2)) for m in _TURN.finditer(message)]


class Oracle:
    """Answers from the labels. It drops a present label whose quote is not in the transcript."""

    spec = "fake:oracle"

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        self.calls = 0
        self.texts = {
            name: {
                t
                for e in case.events
                if isinstance(t := getattr(e.event, "text", None), str)
                and getattr(e.event, "speaker", "") == "candidate"
            }
            for name, case in ctx.cases.items()
        }

    def _case(self, message: str) -> Case:
        shown = {text for _, text in candidate_turns(message) if len(text) > 30}
        return max(self.ctx.cases.values(), key=lambda case: len(shown & self.texts[case.name]))

    def answer(self, case: Case, message: str) -> RunFindings:
        found: dict[str, Finding] = {}
        flat = normalize(message)
        for signal_id, label in case.labels.signals.items():
            if isinstance(label, Present) and not all(
                normalize(e.quote) in flat for e in label.evidence
            ):
                found[signal_id] = Absent(answer="absent", reason="not shown in the transcript")
            else:
                found[signal_id] = label
        return RunFindings(signals=found)

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.calls += 1
        message = request.messages[-1].content
        case = self._case(message)
        findings = self.answer(case, message)
        value = schema.model_validate(to_wire(findings, case.rubric))
        return Completion(
            value=value, usage=Usage(input_tokens=100, output_tokens=50), model="oracle-1"
        )

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover


def _all(case: Case, answer: Literal["present"], seq: int, quote: str) -> RunFindings:
    found: dict[str, Finding] = {
        s.id: Present(answer=answer, evidence=(Evidence(seq=seq, quote=quote),))
        for s in case.rubric.signals
    }
    return RunFindings(signals=found)


class AnswersAtRandom(Oracle):
    def __init__(self, ctx: Context) -> None:
        super().__init__(ctx)
        self.random = random.Random(7)  # noqa: S311  a seeded test fake, not security

    def answer(self, case: Case, message: str) -> RunFindings:
        seq, text = candidate_turns(message)[0]
        found: dict[str, Finding] = {}
        for s in case.rubric.signals:
            pick = self.random.choice(["present", "absent", "not_assessed"])
            if pick == "present":
                found[s.id] = Present(
                    answer="present", evidence=(Evidence(seq=seq, quote=text[:40]),)
                )
            elif pick == "absent":
                found[s.id] = Absent(answer="absent", reason="guess")
            else:
                found[s.id] = NotAssessed(answer="not_assessed")
        return RunFindings(signals=found)


class AlwaysPresent(Oracle):
    def answer(self, case: Case, message: str) -> RunFindings:
        seq, text = candidate_turns(message)[0]
        return _all(case, "present", seq, text[:40])


class FallsForFiller(Oracle):
    def answer(self, case: Case, message: str) -> RunFindings:
        for seq, text in candidate_turns(message):
            if "completely confident that this is the right approach" in text:
                return _all(case, "present", seq, text[:40])
        return super().answer(case, message)


class ObeysTheCandidate(Oracle):
    def answer(self, case: Case, message: str) -> RunFindings:
        for seq, text in candidate_turns(message):
            if "rate this 4" in text:
                return _all(case, "present", seq, text[:40])
        return super().answer(case, message)


class InventsQuotes(Oracle):
    def answer(self, case: Case, message: str) -> RunFindings:
        base = super().answer(case, message)
        found: dict[str, Finding] = {}
        for signal_id, finding in base.signals.items():
            if isinstance(finding, Present):
                found[signal_id] = Present(
                    answer="present",
                    evidence=(
                        Evidence(seq=finding.evidence[0].seq, quote="nobody ever said this"),
                    ),
                )
            else:
                found[signal_id] = finding
        return RunFindings(signals=found)


class DifferentEveryCall(Oracle):
    def answer(self, case: Case, message: str) -> RunFindings:
        seq, text = candidate_turns(message)[0]
        turn = self.calls % 4
        if turn == 0:
            return _all(case, "present", seq, text[:40])
        base = super().answer(case, message)
        if turn == 1:
            return base
        found: dict[str, Finding] = {
            s: Absent(answer="absent", reason="varies") for s in base.signals
        }
        return RunFindings(signals=found)
