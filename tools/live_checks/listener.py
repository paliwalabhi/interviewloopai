"""V3 hand-back: the silent listener on the made-up candidates, one check per passage.

    uv run python tools/live_checks/listener.py --max-usd 0.50 [--runs 3] [--model SPEC]

Uses the key from .env. For each candidate in fixtures/listener/candidates.json it judges every
passage with the passages before it, and prints one line: the flag of each passage (. on track,
D detour, M misread, Q question, T wants time), where the ladder would ask (?) and cut in (!),
and the finished calls against their labels.

Pass (docs/plans/phase-3.md, V3), over 3 runs: no candidate without a drift is cut in on, every
drift is asked about within 3 checks of its label, not before it,
and finished matches 34 of 40 in each run. A failed call makes the run INVALID. Median call under
1.5 s, and a 55 minute interview, from the measured tokens, under 15 cents. Do not lower these.
"""

import asyncio
import json
import statistics
import sys
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

import budget
from pydantic import BaseModel

from interviewloop.content_format import load_pair
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.listener import Judgement, Listener
from interviewloop.models.base import Completion, ModelRequest, Provider, ProviderError

FIXTURES = Path("fixtures/listener/candidates.json")
PROBLEMS = Path("content/problems")
FLAG = {"on_track": ".", "detour": "D", "misread": "M", "question_to_you": "Q", "wants_time": "T"}
# The ladder in docs/plans/phase-3.md, "Turn-taking rules": checks in a row before asking and
# before cutting in, and clean checks that end an episode.
ASK_AFTER = {"detour": 3, "misread": 2}
CUT_AFTER = {"detour": 6, "misread": 4}
CLEAN_TO_END = 2
# A 55 minute interview, at one check about every 20 seconds of speech.
CHECKS_PER_INTERVIEW = 55 * 3
ASK_WITHIN = 3
MEDIAN_BAR_S = 1.5
INTERVIEW_BAR_USD = 0.15
T = TypeVar("T", bound=BaseModel)


def say(*parts: object) -> None:
    sys.stdout.write(" ".join(str(p) for p in parts) + "\n")


@dataclass
class Ladder:
    """Where the interviewer would ask, then cut in, for a run of flagged checks."""

    kind: str | None = None
    streak: int = 0
    clean: int = 0
    asked: bool = False
    cut: bool = False
    marks: list[str] = field(default_factory=list)

    def step(self, judgement: Judgement) -> str:
        kind = judgement.assessment if judgement.assessment in ASK_AFTER else None
        if kind is None:
            self.clean += 1
            if self.clean >= CLEAN_TO_END:
                self.kind, self.streak, self.asked, self.cut = None, 0, False, False
            return ""
        self.clean = 0
        self.streak = self.streak + 1 if kind == self.kind else 1
        self.kind = kind
        if not self.cut and self.streak >= CUT_AFTER[kind]:
            self.cut = True
            return "!"
        if not self.asked and self.streak >= ASK_AFTER[kind]:
            self.asked = True
            return "?"
        return ""


class CountingProvider:
    """Counts failed calls. The listener answers "on track" when a call fails, which would pass."""

    def __init__(self, inner: Provider) -> None:
        self._inner = inner
        self.failures = 0

    @property
    def spec(self) -> str:
        return self._inner.spec

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        try:
            return await self._inner.complete_json(request, schema)
        except ProviderError:
            self.failures += 1
            raise

    def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        return self._inner.stream_text(request)


@dataclass(frozen=True)
class CandidateResult:
    id: str
    drift: str | None
    onset: int | None
    untuned: bool  # written after the prompt was tuned
    flags: str
    marks: str
    asks: tuple[int, ...]  # passages, counted from 1, where it would ask
    cut_in: bool
    redirects: tuple[tuple[int, str], ...]
    matched: int
    labelled: int

    @property
    def drift_ok(self) -> bool:
        if self.drift is None or self.onset is None:
            return not self.cut_in
        return bool(self.asks) and 0 <= self.asks[0] - self.onset < ASK_WITHIN


async def run_candidate(
    listener: Listener, candidate: dict[str, object], seconds: list[float]
) -> CandidateResult:
    problem, _ = load_pair(PROBLEMS / str(candidate["problem"]))
    passages = [str(p) for p in candidate["passages"]]  # type: ignore[attr-defined]
    labels = candidate.get("finished")
    ladder = Ladder()
    flags, marks, matched, labelled = "", "", 0, 0
    asks: list[int] = []
    redirects: list[tuple[int, str]] = []
    cut_in = False
    for n, newest in enumerate(passages, start=1):
        started = time.perf_counter()
        judgement = await listener.judge(problem, passages[: n - 1], newest)
        seconds.append(time.perf_counter() - started)
        flags += FLAG[judgement.assessment]
        mark = ladder.step(judgement)
        marks += mark or " "
        if mark == "?":
            asks.append(n)
        if judgement.redirect:
            redirects.append((n, judgement.redirect))
        cut_in = cut_in or mark == "!"
        if isinstance(labels, list):
            labelled += 1
            matched += int(labels[n - 1] == judgement.finished)
    drift, onset = candidate["drift"], candidate["onset"]
    return CandidateResult(
        id=str(candidate["id"]),
        drift=None if drift is None else str(drift),
        onset=onset if isinstance(onset, int) else None,
        untuned=candidate.get("written") != "plan",
        flags=flags,
        marks=marks,
        asks=tuple(asks),
        cut_in=cut_in,
        redirects=tuple(redirects),
        matched=matched,
        labelled=labelled,
    )


def verdict(
    runs: list[list[CandidateResult]], failures: int, median_s: float, interview_usd: float
) -> str:
    if failures:
        return "INVALID"
    ok = median_s <= MEDIAN_BAR_S and interview_usd <= INTERVIEW_BAR_USD
    for run in runs:
        matched, labelled = sum(r.matched for r in run), sum(r.labelled for r in run)
        ok = ok and all(r.drift_ok for r in run) and matched * 40 >= labelled * 34
    return "PASS" if ok else "FAIL"


def report(result: CandidateResult) -> None:
    say(
        f"{result.id:<24}",
        result.flags,
        f"[{result.marks}]",
        f"drift={result.drift}",
        f"onset={result.onset}",
        f"asks={list(result.asks)}",
        "ok" if result.drift_ok else "FAIL",
        f"finished {result.matched}/{result.labelled}" if result.labelled else "",
    )
    for passage, text in result.redirects:
        say(f"    redirect at {passage}: {text}")


def totals(name: str, results: list[CandidateResult]) -> None:
    say(
        f"{name}: drift rules ok {sum(r.drift_ok for r in results)}/{len(results)},",
        f"finished {sum(r.matched for r in results)}/{sum(r.labelled for r in results)},",
        f"asked with no drift {sum(bool(r.asks) for r in results if r.drift is None)}",
    )


async def main() -> None:
    parser = budget.parser("listener")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default="anthropic:claude-haiku-5-5")
    args = parser.parse_args()
    guard = budget.run_guard(args.max_usd, args.spend_file)
    before = guard.month_total_usd()
    candidates = json.loads(FIXTURES.read_text())["candidates"]
    guards = {
        p.name: LeakGuard.from_folder(p)
        for p in PROBLEMS.iterdir()
        if (p / "problem.toml").exists()
    }
    seconds: list[float] = []
    runs: list[list[CandidateResult]] = []
    async with budget.connect(args.model, guard) as conn:
        provider = CountingProvider(conn.provider)
        listener = Listener(provider, guards)
        for number in range(1, args.runs + 1):
            say(f"run {number}")
            results: list[CandidateResult] = []
            for candidate in candidates:
                results.append(await run_candidate(listener, candidate, seconds))
                report(results[-1])
            runs.append(results)
            totals("all", results)
            totals("not tuned on", [r for r in results if r.untuned])
    spent = guard.month_total_usd() - before
    checks = sum(len(r.flags) for run in runs for r in run)
    median_s = statistics.median(seconds)
    interview_usd = spent / checks * CHECKS_PER_INTERVIEW
    say("model:", args.model, "candidates:", len(candidates), "runs:", args.runs)
    say("failed calls:", provider.failures)
    say("median call s:", round(median_s, 2), f"(bar {MEDIAN_BAR_S})")
    say("spend usd:", round(spent, 4))
    say("55 minute interview usd:", round(interview_usd, 4), f"(bar {INTERVIEW_BAR_USD})")
    say("result:", verdict(runs, provider.failures, median_s, interview_usd))


if __name__ == "__main__":
    asyncio.run(main())
