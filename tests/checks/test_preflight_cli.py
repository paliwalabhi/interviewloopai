from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from oracle import Oracle

from interviewloop.checks.limits import Limit, load_limits
from interviewloop.checks.preflight import PreflightError, make_plan
from interviewloop.checks.store import DayLedger
from interviewloop.cli import Connection, main
from interviewloop.models.spend import PriceTable

ROOT = Path(__file__).parents[2]
PRICES = PriceTable.load()
FREE = "gemini:gemini-3.1-flash-lite"
LIMIT = Limit(requests_per_minute=15, requests_per_day=500)


def test_check_limits_file_has_the_gemini_numbers() -> None:
    limits = load_limits(ROOT / "check_limits.toml")
    assert limits[FREE] == LIMIT
    assert limits[FREE].pace_seconds == 4.0


def test_a_plan_that_passes_the_days_quota_is_refused() -> None:
    with pytest.raises(PreflightError, match="left today"):
        make_plan(FREE, 54, limit=LIMIT, used_today=400, prices=PRICES, yes_spend=False)


def test_a_free_plan_fits_and_is_paced() -> None:
    plan = make_plan(FREE, 54, limit=LIMIT, used_today=0, prices=PRICES, yes_spend=False)
    assert plan.planned_calls == 162
    assert plan.pace_seconds == 4.0
    assert plan.free


def test_a_paid_model_needs_yes_spend_and_shows_the_worst_case() -> None:
    spec = "anthropic:claude-haiku-5-5"
    with pytest.raises(PreflightError, match=r"--yes-spend.*|Worst case \$"):
        make_plan(spec, 6, limit=None, used_today=0, prices=PRICES, yes_spend=False)
    plan = make_plan(spec, 6, limit=None, used_today=0, prices=PRICES, yes_spend=True)
    assert 0 < plan.worst_case_usd < 1


def test_a_model_missing_from_prices_is_refused() -> None:
    with pytest.raises(PreflightError, match="prices.toml"):
        make_plan("gemini:unknown", 6, limit=None, used_today=0, prices=PRICES, yes_spend=False)


def test_the_day_ledger_adds_up_calls(tmp_path: Path) -> None:
    ledger = DayLedger(tmp_path / "days.json")
    assert ledger.used_today(FREE) == 0
    ledger.add(FREE, 30)
    ledger.add(FREE, 12)
    assert ledger.used_today(FREE) == 42


def test_check_command_runs_saves_and_prints_a_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(ROOT)
    from interviewloop.checks.context import load_context

    model = Oracle(load_context(ROOT / "fixtures", ROOT / "content" / "problems"))

    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(model, lambda: 0.0, 5.0)

    fast = tmp_path / "limits.toml"
    fast.write_text(f'[models."{FREE}"]\nrequests_per_minute = 60000\nrequests_per_day = 500\n')
    argv = [
        "check",
        "--model",
        FREE,
        "--only",
        "padding",
        "--runs-dir",
        str(tmp_path),
        "--run-id",
        "r1",
        "--limits",
        str(fast),
        "--limits",
        str(fast),
    ]
    code = main(argv, connect_exact=connect)
    out = capsys.readouterr().out
    assert code == 0
    assert "PASS padding" in out
    assert "not yet validated against human interviewers" in out
    assert (tmp_path / "r1" / "report.md").exists()
    calls = model.calls
    assert main(argv, connect_exact=connect) == 0
    assert model.calls == calls
