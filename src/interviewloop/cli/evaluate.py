"""``interviewloop evaluate`` (``docs/cli.md``)."""

import argparse

from interviewloop.cli.common import PROBLEMS_DIR, Connect, _complain, _db_path, _score
from interviewloop.content_format import (
    ContentError,
    load_problem_rubrics,
)
from interviewloop.evaluator.evaluate import Evaluated
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.job import pace_for
from interviewloop.events import (
    CorruptEventError,
    EventStore,
    SessionId,
    UnknownSessionError,
)
from interviewloop.models.base import parse_spec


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
        problem, rubrics = load_problem_rubrics(problem_dir)
    except ContentError as exc:
        _complain(str(exc))
        return 1
    rubric = rubrics.get(meta.job_level)
    if rubric is None:
        _complain(f"{problem.id} has no {meta.job_level} rubric, the session's job level")
        return 1
    facts = compute_facts(events, problem)
    try:
        parse_spec(args.model)
    except ValueError as exc:
        _complain(str(exc))
        return 1
    pace = pace_for(args.model)

    async with connect(args.model) as connection:
        evaluation = await _score(connection, rubric, events, facts, pace, args.session_id)
    if args.out is not None:
        args.out.write_text(evaluation.model_dump_json(indent=2), encoding="utf-8")
    return 0 if isinstance(evaluation, Evaluated) else 1
