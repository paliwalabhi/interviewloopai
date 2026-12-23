"""F5 hand-back: ask the interviewer again at turns of a saved session.

    uv run python tools/live_checks/replay.py --max-usd 0.30 --session ID --seq 5 36 58 [--spoken]

The database is copied first, so the real one is only read. It prints each reply for a person to
judge: does it rate the answer, answer its own question, or add a requirement the problem lacks?
To replay on older code, put that checkout's src first on PYTHONPATH and give its content/problems
as --problems-dir.
"""

import argparse
import asyncio
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import budget

from interviewloop import content_format
from interviewloop.content_format import load_pair
from interviewloop.events import Event, EventStore, SessionId, Turn
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.session import state_from_events
from interviewloop.settings import InterviewSettings

PROBLEMS = Path("content/problems")
ROLES = Path("content/roles")


def say(*parts: object) -> None:
    sys.stdout.write(" ".join(str(p) for p in parts) + "\n")


def events_up_to(events: list[Event], seq: int) -> list[Event]:
    """The log as it stood when the candidate's turn ``seq`` had just been written."""
    for event in events:
        body = event.event
        if event.seq == seq and isinstance(body, Turn) and body.speaker == "candidate":
            return [e for e in events if e.seq <= seq]
    raise ValueError(f"seq {seq} is not a candidate turn")


def copy_database(source: Path, target: Path) -> None:
    """A whole copy, with the writes still in the -wal file, which copying the file would miss."""
    with closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as read:
        with closing(sqlite3.connect(target)) as write:
            read.backup(write)


def session_id(database: Path, start: str) -> SessionId:
    with closing(sqlite3.connect(database)) as db:
        ids = [str(row[0]) for row in db.execute("SELECT id FROM sessions")]
    found = [i for i in ids if i.startswith(start)]
    if len(found) != 1:
        raise SystemExit(f"{len(found)} sessions match {start!r}")
    return SessionId(found[0])


def sentences(text: str) -> int:
    return len(re.findall(r"[.?!](?:\s|$)", text.strip()))


def spoken_faults(text: str) -> list[str]:
    """What cannot be read aloud: lists and symbols. Length is shown, not judged."""
    faults = []
    if re.search(r"(^|\n)\s*(?:[-*•]|\d+\.)\s|[`#*_|<>{}]", text):
        faults.append("symbols")
    return faults


async def ask(interviewer: ModelInterviewer, ctx: iv.TurnContext) -> str:
    said = []
    async for part in interviewer.reply(ctx):
        if isinstance(part, iv.Said):
            said.append(part.text)
        elif isinstance(part, iv.Withheld):
            said.append(f"[withheld: {part.reason}]")
        elif isinstance(part, iv.GiveHint):
            said.append("[gave a hint instead]")
    return " ".join(said)


async def main() -> None:
    parser: argparse.ArgumentParser = budget.parser("replay")
    parser.add_argument("--db", type=Path, default=Path("interviewloop.db"))
    parser.add_argument("--session", required=True, help="the id, or its first characters")
    parser.add_argument("--seq", type=int, nargs="+", required=True)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--spoken", action="store_true")
    parser.add_argument("--model", default="anthropic:claude-haiku-5-5")
    parser.add_argument("--problems-dir", type=Path, default=PROBLEMS)
    parser.add_argument("--roles-dir", type=Path, default=ROLES)
    args = parser.parse_args()
    guard = budget.run_guard(args.max_usd, args.spend_file)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "replay.db"
        copy_database(args.db, copy)
        sid = session_id(copy, args.session)
        store = EventStore(copy)
        meta, events = store.get_meta(sid), store.read(sid)
    problem, _ = load_pair(args.problems_dir / meta.problem_id)
    guards = {problem.id: LeakGuard.from_folder(args.problems_dir / meta.problem_id)}
    settings = InterviewSettings()
    timings = {
        "coding": settings.hint_timing("coding"),
        "design": settings.hint_timing("design"),
    }
    faulted = 0
    async with budget.connect(args.model, guard) as conn:
        # A checkout from before role files, put first on PYTHONPATH for "before", has no roles.
        find_role = getattr(content_format, "find_role", None)
        if find_role is not None:
            roles = {problem.id: find_role(args.roles_dir, problem.id)}
            interviewer = ModelInterviewer(conn.provider, guards, timings, roles)  # type: ignore[arg-type]
        else:
            interviewer = ModelInterviewer(conn.provider, guards, timings)  # type: ignore[arg-type,call-arg]
        for seq in args.seq:
            upto = events_up_to(events, seq)
            turn = upto[-1].event
            state = state_from_events(upto, problem, turn.at_ms)
            extra = {"spoken": True} if args.spoken else {}
            ctx = iv.TurnContext(sid, problem, upto, state, "checked", turn.at_ms, **extra)
            say(f"\nseq {seq} candidate:", getattr(turn, "text", ""))
            for number in range(1, args.repeats + 1):
                reply = await ask(interviewer, ctx)
                faults = spoken_faults(reply) if args.spoken else []
                faulted += bool(faults)
                flag = f"<{','.join(faults)}>" if faults else ""
                length = f"({sentences(reply)} sentences)" if args.spoken else ""
                say(f"  {number}. {reply}", length, flag)
    say("model:", args.model, "replies:", len(args.seq) * args.repeats)
    if args.spoken:
        say("replies breaking the spoken style:", faulted)
    say("spend usd:", round(guard.month_total_usd(), 4))


if __name__ == "__main__":
    asyncio.run(main())
