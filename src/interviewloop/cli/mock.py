"""``interviewloop mock`` (``docs/cli.md``)."""

import argparse

from interviewloop.cli.common import Connect, _complain, _db_path, _load, _say, _score, _write
from interviewloop.content_format import (
    ContentError,
    find_role,
    load_pair,
    roles_dir_for,
)
from interviewloop.content_format.models import InterviewType
from interviewloop.evaluator.evaluate import Evaluated
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.job import pace_for
from interviewloop.events import EventStore
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.mock import MockInterview, NextLine, StdinLines
from interviewloop.models.base import parse_spec
from interviewloop.session import (
    Clock,
    HintTiming,
    SessionService,
)
from interviewloop.settings import InterviewSettings


async def _mock(
    args: argparse.Namespace, connect_exact: Connect, next_line: NextLine | None, clock: Clock
) -> int:
    problem_dir = args.problems_dir / args.problem_id
    try:
        problem, rubric = load_pair(problem_dir)
        guard = LeakGuard.from_folder(problem_dir)
        role = find_role(roles_dir_for(args.problems_dir), problem.id)
        parse_spec(args.model)
    except (ContentError, ValueError, OSError) as exc:
        _complain(str(exc))
        return 1
    settings = _load(InterviewSettings)
    store = EventStore(_db_path(args.db))
    service = SessionService(store, clock, {problem.id: problem})
    timings: dict[InterviewType, HintTiming] = settings.hint_timings()
    async with connect_exact(args.model) as connection:
        interviewer = ModelInterviewer(
            connection.provider, {problem.id: guard}, timings, {problem.id: role}
        )
        extractor = StatedNumberExtractor(connection.provider)
        session_id = service.start(problem.id)
        _say(f"Session {session_id}. Answers are written to {_db_path(args.db)}.")
        mock = MockInterview(
            service, interviewer, extractor, problem, session_id, settings.reply_mode, _write
        )
        try:
            await mock.run(next_line or StdinLines())
        except KeyboardInterrupt:
            service.end(session_id)
        _say(f"\nSession {session_id} is saved.")
        if args.no_score:
            _say(f"Score it later with: interviewloop evaluate {session_id} --model {args.model}")
            return 0
        pace = pace_for(args.model)
        events = store.read(session_id)
        facts = compute_facts(events, problem)
        evaluation = await _score(connection, rubric, events, facts, pace, session_id)
    return 0 if isinstance(evaluation, Evaluated) else 1
