"""Q13a live (copied from q7b): end the session and read the scorecard. Q7b live: a full design interview through the real server (uvicorn, real HTTP) on Haiku. Takes --max-usd (tools/live_checks/budget.py)."""

# ruff: noqa: E501
import asyncio
import json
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


ARGS = budget.parser("evaluation time").parse_args()
GUARD = budget.run_guard(ARGS.max_usd, ARGS.spend_file)
CONNECT = budget.connector(GUARD)


async def main() -> None:
    tmp = Path(tempfile.mkdtemp())
    async with CONNECT(SPEC) as conn:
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
            scoring_source=_providers(CONNECT),
            scoring_model=SPEC,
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
            for text in TURNS + TURNS:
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
            n_events = len((await c.get(f"/api/sessions/{sid}/events")).json()["events"])
            say("events before end:", n_events)
            t_end = time.monotonic()
            await c.post(f"/api/sessions/{sid}/end")
            (await c.post(f"/api/sessions/{sid}/rescore", json={})).raise_for_status()
            while True:
                st = (await c.get(f"/api/sessions/{sid}/evaluation")).json()
                if st["status"] not in ("not_started", "running"):
                    break
                await asyncio.sleep(0.5)
            took = time.monotonic() - t_end
            say(
                "evaluation:",
                st["status"],
                "attempts",
                st["attempts"],
                "seconds",
                round(took, 1),
                "models",
                st["models"],
            )
            card = (await c.get(f"/api/sessions/{sid}/scorecard")).json()
            if card["status"] == "evaluated":
                for d in card["dimensions"]:
                    nq = sum(len(sg["evidence"]) for sg in d["signals"])
                    say(
                        " ",
                        d["id"],
                        "level",
                        d["level"],
                        d["confidence"],
                        d["run_levels"],
                        "quotes",
                        nq,
                        "missing",
                        [m["id"] for m in d["why_not_higher"]],
                    )
                say(
                    "label:",
                    card["label"],
                    "| integrity:",
                    card["integrity"],
                    "| strengths:",
                    len(card["unscored_strengths"]),
                )
                evs = {
                    e["seq"]: e
                    for e in (await c.get(f"/api/sessions/{sid}/events")).json()["events"]
                }
                bad = [
                    e
                    for d in card["dimensions"]
                    for sg in d["signals"]
                    for e in sg["evidence"]
                    if e["seq"] not in evs
                ]
                say("quotes pointing at a missing event:", len(bad))
            else:
                say("FAILED reasons:", card["reasons"])
            disp = await c.post(
                f"/api/sessions/{sid}/score-disputes",
                json={"reason": "live check", "dimension_id": None},
            )
            say("dispute:", disp.status_code)
        server.should_exit = True
        await task
        say("spend usd:", round(conn.month_spend_usd() - before, 4))


asyncio.run(main())
