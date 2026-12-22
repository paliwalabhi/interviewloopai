"""V3 hand-back: the silent listener on the made-up candidates, one check per passage.

    uv run python tools/live_checks/listener.py --max-usd 0.50 [--runs 3] [--model SPEC]

Uses the key from .env. For each candidate in fixtures/listener/candidates.json it judges every
passage with the passages before it, and prints one line: the flag of each passage (. on track,
D detour, M misread, Q question, T wants time), where the ladder would ask (?) and cut in (!),
and the finished calls against their labels.

Pass (docs/plans/phase-3.md, V3), over 3 runs: no candidate without a drift is cut in on, every
drift is asked about within 3 checks of its label, and finished matches 34 of 40. Median call under
1.5 s, and a 55 minute interview, from the measured tokens, under 15 cents. Do not lower these.
"""

import asyncio
import json
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import budget

from interviewloop.content_format import load_pair
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.listener import Judgement, Listener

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


async def run_candidate(
    listener: Listener, candidate: dict[str, object], seconds: list[float]
) -> tuple[bool, bool, int, int]:
    problem, _ = load_pair(PROBLEMS / str(candidate["problem"]))
    passages = [str(p) for p in candidate["passages"]]  # type: ignore[attr-defined]
    labels = candidate.get("finished")
    ladder = Ladder()
    flags, marks, matched, labelled = "", "", 0, 0
    first_ask: int | None = None
    cut_in = False
    for n, newest in enumerate(passages, start=1):
        started = time.perf_counter()
        judgement = await listener.judge(problem, passages[: n - 1], newest)
        seconds.append(time.perf_counter() - started)
        flags += FLAG[judgement.assessment]
        mark = ladder.step(judgement)
        marks += mark or " "
        if mark == "?" and first_ask is None:
            first_ask = n
        cut_in = cut_in or mark == "!"
        if isinstance(labels, list):
            labelled += 1
            matched += int(labels[n - 1] == judgement.finished)
    onset = candidate["onset"]
    drift_ok = (
        not cut_in
        if candidate["drift"] is None
        else first_ask is not None and isinstance(onset, int) and first_ask - onset < 3
    )
    say(
        f"{candidate['id']:<24}",
        flags,
        f"[{marks}]",
        f"drift={candidate['drift']}",
        f"onset={onset}",
        f"asked_at={first_ask}",
        "ok" if drift_ok else "FAIL",
        f"finished {matched}/{labelled}" if labelled else "",
    )
    return drift_ok, cut_in, matched, labelled


async def main() -> None:
    parser = budget.parser("listener")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default="anthropic:claude-haiku-5-5")
    args = parser.parse_args()
    guard = budget.run_guard(args.max_usd, args.spend_file)
    candidates = json.loads(FIXTURES.read_text())["candidates"]
    guards = {
        p.name: LeakGuard.from_folder(p)
        for p in PROBLEMS.iterdir()
        if (p / "problem.toml").exists()
    }
    seconds: list[float] = []
    checks = 0
    all_ok = True
    async with budget.connect(args.model, guard) as conn:
        listener = Listener(conn.provider, guards)
        for run in range(1, args.runs + 1):
            say(f"run {run}")
            matched = labelled = 0
            for candidate in candidates:
                ok, _, m, n = await run_candidate(listener, candidate, seconds)
                all_ok = all_ok and ok
                matched, labelled = matched + m, labelled + n
                checks += len(candidate["passages"])
            say(f"finished matched {matched} of {labelled} (bar 34 of 40)")
    spent = guard.month_total_usd()
    say("median call s:", round(statistics.median(seconds), 2), "(bar 1.5)")
    say("spend usd:", round(spent, 4))
    if checks:
        say(
            "55 minute interview usd:",
            round(spent / checks * CHECKS_PER_INTERVIEW, 4),
            "(bar 0.15)",
        )
    say("drift rules:", "all pass" if all_ok else "FAIL")


if __name__ == "__main__":
    asyncio.run(main())
