"""Q7b live: a full design interview through the real server (uvicorn, real HTTP) on Haiku. Takes --max-usd (tools/live_checks/budget.py)."""

# ruff: noqa: E501
import argparse
import asyncio
import json
import logging
import statistics
import sys
import tempfile
import time
from pathlib import Path

import budget
import httpx
import uvicorn

from interviewloop.cli import _providers
from interviewloop.main import create_app
from interviewloop.server import build_parts
from interviewloop.session import SystemClock
from interviewloop.settings import InterviewSettings


def say(*parts: object) -> None:
    sys.stdout.write(" ".join(str(p) for p in parts) + "\n")


SPEC = "anthropic:claude-haiku-5-5"
PORT = 8765
# F5: at most 2 s over the 1.15 s baseline, which is inside the 8 s limit.
START_BAR_S = 3.15
TURNS = [
    "Let me clarify first. How many cases per day does the shared case system get, and who edits them?",
    "I assume about 70,000 cases a day, so roughly 0.8 cases per second on average, and maybe 20 per second at peak.",
    "I'd put an API behind a queue, with a worker pool and a store for case state. Does that fit?",
    "Each case is about 2 KB, so 70,000 a day is around 140 MB a day, about 50 GB a year.",
    "For failure, workers retry with backoff and a dead letter queue holds poison messages.",
    "What would you want me to cover about consistency between two agents editing one case?",
    "I'd use optimistic versioning on the case row so a stale write is rejected and retried.",
    "For cost, one model call per case step, maybe 5 calls per case, so 350,000 calls a day.",
    "Monitoring: queue depth, retry rate, and an eval set run nightly.",
    "I think that covers it. Anything I missed on scaling?",
]


class FailedCalls(logging.Handler):
    """Model calls that failed and were retried. Their waits are not the interviewer's speed."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        self.count += record.getMessage().startswith("model call failed")


def verdict(median_s: float, errors: int, failed_calls: int) -> str:
    if failed_calls:
        return "INVALID"
    return "PASS" if not errors and median_s <= START_BAR_S else "FAIL"


def arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = budget.parser("reply speed")
    parser.add_argument("--model", default=SPEC)
    parser.add_argument("--pace-s", type=float, default=0.0, help="wait this long between turns")
    return parser.parse_args(argv)


async def main() -> None:
    args = arguments()
    failed = FailedCalls()
    logging.getLogger("interviewloop.models").addHandler(failed)
    connect = budget.connector(budget.run_guard(args.max_usd, args.spend_file))
    tmp = Path(tempfile.mkdtemp())
    async with connect(args.model) as conn:
        before = conn.month_spend_usd()
        parts = build_parts(
            conn.provider,
            problems_dir=Path("content/problems"),
            store=__import__("interviewloop.events", fromlist=["EventStore"]).EventStore(
                tmp / "e.db"
            ),
            clock=SystemClock(),
            settings=InterviewSettings(),
            db_path=tmp / "e.db",
            scoring_source=_providers(connect),
            scoring_model=args.model,
        )
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(parts, Path("web/dist")),
                host="127.0.0.1",
                port=PORT,
                log_level="warning",
            )
        )
        task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.05)
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{PORT}", timeout=120) as c:
            say(
                "web index:",
                (await c.get("/")).status_code,
                "health:",
                (await c.get("/api/health")).status_code,
            )
            sid = (await c.post("/api/sessions", json={"problem_id": "shared-case"})).json()[
                "session_id"
            ]
            starts, totals, kinds = [], [], []
            for number, text in enumerate(TURNS):
                if number:
                    await asyncio.sleep(args.pace_s)
                t0 = time.monotonic()
                first = None
                frames = []
                async with c.stream("POST", f"/api/sessions/{sid}/turn", json={"text": text}) as r:
                    async for line in r.aiter_lines():
                        if line.startswith("data: "):
                            f = json.loads(line[6:])
                            frames.append(f["type"])
                            if first is None and f["type"] not in ("accepted",):
                                first = time.monotonic() - t0
                totals.append(time.monotonic() - t0)
                starts.append(first or totals[-1])
                kinds.append(frames)
            await c.post(f"/api/sessions/{sid}/diagram", json={"scene": {"elements": []}})
            n = await c.post(f"/api/sessions/{sid}/nudge")
            end = (await c.post(f"/api/sessions/{sid}/end")).json()
            ev = (await c.get(f"/api/sessions/{sid}/events")).json()
        server.should_exit = True
        await task
        counts: dict[str, int] = {}
        for e in ev["events"]:
            counts[e["event"]["kind"]] = counts.get(e["event"]["kind"], 0) + 1
        say("frames per turn:", [",".join(sorted(set(k))) for k in kinds][:3], "...")
        errs = [k for ks in kinds for k in ks if k in ("error", "withheld")]
        say("error/withheld frames:", errs)
        say("event counts:", counts)
        say("nudge status:", n.status_code, "ended:", end["ended"])
        say(
            "reply start s:",
            [round(s, 1) for s in starts],
            "median",
            round(statistics.median(starts), 2),
        )
        say("reply total s median:", round(statistics.median(totals), 2))
        say("spend usd:", round(conn.month_spend_usd() - before, 4))
        say("model:", args.model, "turns:", len(TURNS))
        say("failed model calls:", failed.count)
        outcome = verdict(statistics.median(starts), len(errs), failed.count)
        say("result:", outcome, f"(median reply start bar {START_BAR_S} s)")


if __name__ == "__main__":
    asyncio.run(main())
