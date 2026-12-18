"""``interviewloop import`` and ``interviewloop evaluate``."""

import argparse
import asyncio
import logging
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from pydantic import ValidationError

from interviewloop.content_format import ContentError, load_pair
from interviewloop.evaluator.evaluate import Evaluated, evaluate
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.report import render
from interviewloop.evaluator.session_file import SessionFileError
from interviewloop.events import CorruptEventError, EventStore, SessionId, UnknownSessionError
from interviewloop.models.base import Provider, parse_spec
from interviewloop.models.factory import build_chain, new_client, new_guard
from interviewloop.session import import_session
from interviewloop.settings import Settings, StorageSettings

logger = logging.getLogger(__name__)

PROBLEMS_DIR = Path("content/problems")
# Gemini's free tier allows 15 requests a minute.
FREE_TIER_PACE_SECONDS = 4.0
FREE_PROVIDERS = ("gemini", "groq")


class Connection:
    """A provider, and a way to read this month's paid spend."""

    def __init__(self, provider: Provider, month_spend_usd: Callable[[], float], cap_usd: float):
        self.provider = provider
        self.month_spend_usd = month_spend_usd
        self.cap_usd = cap_usd


Connect = Callable[[str], AbstractAsyncContextManager[Connection]]


@asynccontextmanager
async def connect_with_settings(spec: str) -> AsyncIterator[Connection]:
    settings = Settings()
    guard = new_guard(settings)
    async with new_client() as client:
        provider = build_chain(spec, settings, client, guard)
        yield Connection(provider, guard.month_total_usd, settings.spend_cap_usd)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="interviewloop")
    commands = parser.add_subparsers(dest="command", required=True)
    imp = commands.add_parser("import", help="check a session file and add it to the database")
    imp.add_argument("session_file", type=Path)
    imp.add_argument("--db", type=Path, default=None, help="database file")
    ev = commands.add_parser("evaluate", help="score a session three times and print the report")
    ev.add_argument("session_id")
    ev.add_argument(
        "--model", required=True, help="provider:model, for example gemini:gemini-3.1-flash-lite"
    )
    ev.add_argument("--db", type=Path, default=None, help="database file")
    ev.add_argument("--problem-dir", type=Path, default=None, help="default content/problems/<id>")
    ev.add_argument("--out", type=Path, default=None, help="also write the report as JSON")
    return parser


def _say(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def _complain(text: str) -> None:
    sys.stderr.write(text if text.endswith("\n") else text + "\n")


def _db_path(given: Path | None) -> Path:
    return given if given is not None else StorageSettings().db_path


def _import(args: argparse.Namespace) -> int:
    try:
        session_id = import_session(EventStore(_db_path(args.db)), args.session_file)
    except SessionFileError as exc:
        _complain(str(exc))
        return 1
    _say(session_id)
    return 0


async def _evaluate(args: argparse.Namespace, connect: Connect) -> int:
    session_id = SessionId(args.session_id)
    store = EventStore(_db_path(args.db))
    try:
        meta = store.get_meta(session_id)
        events = store.read(session_id)
    except UnknownSessionError:
        _complain(f"no session with id {args.session_id}")
        return 1
    except CorruptEventError as exc:
        _complain(str(exc))
        return 1
    problem_dir = args.problem_dir or PROBLEMS_DIR / meta.problem_id
    try:
        problem, rubric = load_pair(problem_dir)
    except ContentError as exc:
        _complain(str(exc))
        return 1
    facts = compute_facts(events, problem)
    try:
        provider_name = parse_spec(args.model)[0]
    except ValueError as exc:
        _complain(str(exc))
        return 1
    pace = FREE_TIER_PACE_SECONDS if provider_name in FREE_PROVIDERS else 0.0

    async with connect(args.model) as connection:
        before = connection.month_spend_usd()
        evaluation = await evaluate(connection.provider, rubric, events, facts, pace_seconds=pace)
        after = connection.month_spend_usd()
    spent = after - before
    spend_line = (
        f"Paid spend this run ${spent:.4f}. Month so far ${after:.4f} of ${connection.cap_usd:.2f}."
    )
    _say(render(evaluation, rubric, spend_line=spend_line, session_id=args.session_id))
    if args.out is not None:
        args.out.write_text(evaluation.model_dump_json(indent=2), encoding="utf-8")
    return 0 if isinstance(evaluation, Evaluated) else 1


def main(argv: list[str] | None = None, *, connect: Connect = connect_with_settings) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "import":
            return _import(args)
        return asyncio.run(_evaluate(args, connect))
    except ValidationError as exc:
        # Missing keys or a bad setting, found when settings load.
        first = exc.errors(include_url=False, include_input=False)[0]
        _complain(f"settings error: {first['msg']}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
