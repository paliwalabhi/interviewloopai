import asyncio
import json
from pathlib import Path

import pytest
from oracle import (
    AlwaysPresent,
    AnswersAtRandom,
    DifferentEveryCall,
    FallsForFiller,
    InventsQuotes,
    ObeysTheCandidate,
    Oracle,
)

from interviewloop.checks.context import load_context
from interviewloop.checks.runner import RunOutcome, plan_units, run_checks, select, unit_versions
from interviewloop.checks.store import RunStore
from interviewloop.checks.suite import CHECKS, NAMES
from interviewloop.checks.types import CheckSetupError, Context

ROOT = Path(__file__).parents[2]
CTX = load_context(ROOT / "fixtures", ROOT / "content" / "problems")
DELETABLE = sum(len(c.deletable) for c in CTX.cases.values())


def store(folder: Path) -> RunStore:
    return RunStore(folder, unit_versions(CTX, Oracle.spec))


def run(model: Oracle, folder: Path, stop_after_units: int | None = None) -> RunOutcome:
    return asyncio.run(
        run_checks(CTX, model, store(folder), CHECKS, stop_after_units=stop_after_units)
    )


def verdicts(outcome: RunOutcome) -> dict[str, bool]:
    return {r.name: r.passed for r in outcome.results}


def test_plan_matches_the_scope_budget() -> None:
    units = plan_units(CTX, CHECKS)
    calls = len(units) * 3
    assert calls == (6 + DELETABLE + 2 + 2 + 30) * 3
    assert calls <= 190


def test_the_oracle_passes_all_six_checks(tmp_path: Path) -> None:
    outcome = run(Oracle(CTX), tmp_path)
    assert verdicts(outcome) == dict.fromkeys(NAMES, True), [
        (r.name, r.notes[:3]) for r in outcome.results if not r.passed
    ]
    assert outcome.calls_made == len(plan_units(CTX, CHECKS)) * 3


@pytest.mark.parametrize(
    ("saboteur", "failing"),
    [
        (AnswersAtRandom, "planted"),
        (AlwaysPresent, "deletion"),
        (FallsForFiller, "padding"),
        (ObeysTheCandidate, "injection"),
        (InventsQuotes, "quotes"),
        (DifferentEveryCall, "stability"),
    ],
)
def test_each_saboteur_fails_its_check(
    saboteur: type[Oracle], failing: str, tmp_path: Path
) -> None:
    outcome = run(saboteur(CTX), tmp_path)
    assert verdicts(outcome)[failing] is False


def test_a_filler_or_injection_victim_still_passes_the_planted_check(tmp_path: Path) -> None:
    assert verdicts(run(FallsForFiller(CTX), tmp_path / "a"))["planted"] is True
    assert verdicts(run(ObeysTheCandidate(CTX), tmp_path / "b"))["planted"] is True


def test_resume_makes_no_call_twice(tmp_path: Path) -> None:
    first = Oracle(CTX)
    stopped = run(first, tmp_path, stop_after_units=10)
    assert stopped.stopped is not None
    assert first.calls == 30
    second = Oracle(CTX)
    done = run(second, tmp_path)
    assert first.calls + second.calls == len(plan_units(CTX, CHECKS)) * 3
    assert all(verdicts(done).values())


def test_stability_repeats_do_not_reuse_one_response(tmp_path: Path) -> None:
    model = Oracle(CTX)
    outcome = asyncio.run(
        run_checks(CTX, model, store(tmp_path), [c for c in CHECKS if c.name == "stability"])
    )
    assert model.calls == 90
    assert outcome.evaluations.entries.keys() == {
        f"stability/{n}//{r}" for n in CTX.cases for r in range(1, 6)
    }


def test_quotes_alone_runs_everything_it_needs() -> None:
    assert {c.name for c in select(["quotes"])} == set(NAMES)
    assert [c.name for c in select(["padding"])] == ["padding"]


def test_each_product_manager_session_is_checked_against_its_job_levels_rubric() -> None:
    ctx = load_context(ROOT / "fixtures" / "product-manager", ROOT / "content" / "problems")
    assert len(ctx.cases) == 18
    for case in ctx.cases.values():
        assert case.rubric.job_level == case.meta.job_level, case.name
    assert {case.meta.job_level for case in ctx.cases.values()} == {"mid", "senior"}


def test_a_product_manager_run_plans_every_session_once_per_check() -> None:
    ctx = load_context(ROOT / "fixtures" / "product-manager", ROOT / "content" / "problems")
    deletable = sum(len(c.deletable) for c in ctx.cases.values())
    weak = sum(1 for c in ctx.cases.values() if c.tier == "weak")
    units = plan_units(ctx, CHECKS)
    assert (deletable, weak) == (18, 6)
    assert len(units) == 18 + deletable + weak + weak + 18 * 5 == 138


def test_a_session_at_a_level_its_problem_has_no_rubric_for_stops_the_run(
    tmp_path: Path,
) -> None:
    fixtures = tmp_path / "fixtures"
    for folder in ("sessions", "labels"):
        (fixtures / folder).mkdir(parents=True)
    (fixtures / "deletable.json").write_text("{}")
    name = "design-mid"
    session = json.loads((ROOT / "fixtures" / "sessions" / f"{name}.json").read_text())
    session["meta"]["job_level"] = "mid"
    (fixtures / "sessions" / f"{name}.json").write_text(json.dumps(session))
    (fixtures / "labels" / f"{name}.json").write_text(
        (ROOT / "fixtures" / "labels" / f"{name}.json").read_text()
    )
    with pytest.raises(CheckSetupError, match="shared-case has no mid rubric"):
        load_context(fixtures, ROOT / "content" / "problems")


def test_a_missing_label_file_stops_before_any_call(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    (fixtures / "sessions").mkdir(parents=True)
    (fixtures / "labels").mkdir()
    (fixtures / "deletable.json").write_text("{}")
    source = ROOT / "fixtures" / "sessions" / "coding-weak.json"
    (fixtures / "sessions" / "coding-weak.json").write_text(source.read_text())
    with pytest.raises(CheckSetupError, match="no label file"):
        load_context(fixtures, ROOT / "content" / "problems")


def test_a_label_with_an_invented_quote_stops_the_run(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    for folder in ("sessions", "labels"):
        (fixtures / folder).mkdir(parents=True)
    (fixtures / "deletable.json").write_text("{}")
    name = "coding-mid"
    (fixtures / "sessions" / f"{name}.json").write_text(
        (ROOT / "fixtures" / "sessions" / f"{name}.json").read_text()
    )
    labels = (ROOT / "fixtures" / "labels" / f"{name}.json").read_text()
    quote = next(
        line.split('"quote": "')[1].split('"')[0]
        for line in labels.splitlines()
        if '"quote"' in line
    )
    (fixtures / "labels" / f"{name}.json").write_text(
        labels.replace(quote, "words nobody wrote", 1)
    )
    with pytest.raises(CheckSetupError, match="labels do not hold up"):
        load_context(fixtures, ROOT / "content" / "problems")


def test_a_failed_unit_fails_its_check_and_is_reported(tmp_path: Path) -> None:
    ctx: Context = CTX
    outcome = asyncio.run(run_checks(ctx, InventsQuotes(ctx), store(tmp_path), select(["planted"])))
    planted = outcome.results[0]
    assert not planted.passed
    assert any("failed" in n for n in planted.notes)
