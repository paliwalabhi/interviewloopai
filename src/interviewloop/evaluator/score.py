"""Score a session from findings files, with no model.

``python -m interviewloop.evaluator.score SESSION FINDINGS [FINDINGS FINDINGS] PROBLEM_FOLDER``

Give one findings file to see one run, or three to combine them.
"""

import sys
from pathlib import Path

from pydantic import ValidationError

from interviewloop.content_format import ContentError, load_problem_rubrics
from interviewloop.evaluator.combine import combine
from interviewloop.evaluator.facts import Facts, compute_facts
from interviewloop.evaluator.findings import RunFindings, rubric_mismatches
from interviewloop.evaluator.levels import DimensionResult, MissingFindingError, score_run
from interviewloop.evaluator.quotes import check_quotes
from interviewloop.evaluator.session_file import SessionFileError, load_session_file

USAGE = (
    "usage: python -m interviewloop.evaluator.score "
    "<session.json> <findings.json> [<findings.json> <findings.json>] <problem-folder>\n"
)


def _level_text(level: int | None) -> str:
    return "not assessed" if level is None else str(level)


def _detail(caps: tuple[str, ...], missing: tuple[str, ...]) -> str:
    text = ""
    if caps:
        text += f"; caps: {', '.join(caps)}"
    if missing:
        text += f"; missing: {', '.join(missing)}"
    return text


def _single_line(result: DimensionResult) -> str:
    if result.level is None:
        return f"{result.dimension_id}: not assessed"
    before = f" (before caps {result.level_before_caps})" if result.caps_applied else ""
    return (
        f"{result.dimension_id}: level {result.level}{before}"
        f"{_detail(result.caps_applied, result.missing_for_next)}"
    )


def _facts_line(facts: Facts) -> str:
    rate = "unknown" if facts.hidden_pass_rate is None else f"{facts.hidden_pass_rate:.2f}"
    return (
        f"facts: hidden pass rate {rate}, hints {facts.hint_count} "
        f"(max level {facts.max_hint_level}), paste {facts.paste_count}, "
        f"focus loss {facts.focus_loss_count}\n"
    )


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 5):
        sys.stderr.write(USAGE)
        return 2
    session_path, *findings_paths, problem_dir = (Path(a) for a in argv)
    try:
        meta, events = load_session_file(session_path)
        problem, rubrics = load_problem_rubrics(problem_dir)
        if meta.job_level not in rubrics:
            raise ContentError(f"{problem_dir.name}: no {meta.job_level} rubric")
        rubric = rubrics[meta.job_level]
        runs_findings = [
            RunFindings.model_validate_json(p.read_text(encoding="utf-8")) for p in findings_paths
        ]
    except (SessionFileError, ContentError, ValidationError, OSError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1

    problems: list[str] = []
    for index, findings in enumerate(runs_findings, start=1):
        problems += [f"run {index}: {m}" for m in rubric_mismatches(findings, rubric)]
        problems += [
            f"run {index}: {e.where} seq {e.seq}: {e.kind}" for e in check_quotes(findings, events)
        ]
    if problems:
        sys.stderr.write("\n".join(problems) + "\n")
        return 1

    facts = compute_facts(events, problem)
    try:
        results = [score_run(rubric, f, facts) for f in runs_findings]
    except MissingFindingError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1

    if len(results) == 1:
        for result in results[0].dimensions:
            sys.stdout.write(_single_line(result) + "\n")
    else:
        for outcome in combine(results):
            runs = ", ".join(_level_text(v) for v in outcome.run_levels)
            sys.stdout.write(
                f"{outcome.dimension_id}: level {_level_text(outcome.level)} "
                f"(confidence {outcome.confidence}; runs {runs})"
                f"{_detail(outcome.caps_applied, outcome.missing_for_next)}\n"
            )
    sys.stdout.write("quotes: ok\n")
    sys.stdout.write(_facts_line(facts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
