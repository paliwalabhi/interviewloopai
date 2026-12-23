"""Load the planted sessions and their labels, and refuse to run on a bad fixture."""

import json
from pathlib import Path

from pydantic import ValidationError

from interviewloop.checks.types import Case, CheckSetupError, Context
from interviewloop.content_format import ContentError, load_problem_rubrics
from interviewloop.evaluator.computed import computed_findings
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.findings import RunFindings, rubric_mismatches
from interviewloop.evaluator.quotes import check_quotes
from interviewloop.evaluator.session_file import SessionFileError, load_session_file


def load_context(fixtures: Path, problems: Path) -> Context:
    session_files = sorted((fixtures / "sessions").glob("*.json"))
    if not session_files:
        raise CheckSetupError(f"no session files in {fixtures / 'sessions'}")
    try:
        deletable = json.loads((fixtures / "deletable.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckSetupError(f"deletable.json: {exc}") from exc
    cases: dict[str, Case] = {}
    for path in session_files:
        name = path.stem
        label_path = fixtures / "labels" / f"{name}.json"
        if not label_path.exists():
            raise CheckSetupError(f"{name}: no label file at {label_path}")
        try:
            meta, events = load_session_file(path)
            labels = RunFindings.model_validate_json(label_path.read_text(encoding="utf-8"))
            problem, rubrics = load_problem_rubrics(problems / meta.problem_id)
            if meta.job_level not in rubrics:
                raise CheckSetupError(f"{name}: {meta.problem_id} has no {meta.job_level} rubric")
            rubric = rubrics[meta.job_level]
        except (SessionFileError, ValidationError, ContentError) as exc:
            raise CheckSetupError(f"{name}: {exc}") from exc
        problems_found = rubric_mismatches(labels, rubric) + [
            f"{e.where} seq {e.seq}: {e.kind}" for e in check_quotes(labels, events)
        ]
        if problems_found:
            raise CheckSetupError(f"{name}: labels do not hold up: {'; '.join(problems_found)}")
        facts = compute_facts(events, problem)
        for signal_id, expected in computed_findings(rubric, facts).items():
            if labels.signals[signal_id].answer != expected.answer:
                raise CheckSetupError(
                    f"{name}: label for computed signal {signal_id} should be {expected.answer}"
                )
        listed = tuple(deletable.get(name, ()))
        for signal_id in listed:
            finding = labels.signals.get(signal_id)
            if finding is None or finding.answer != "present":
                raise CheckSetupError(
                    f"{name}: deletable signal {signal_id} is not labelled present"
                )
        cases[name] = Case(name, meta, tuple(events), problem, rubric, labels, listed)
    return Context(cases)
