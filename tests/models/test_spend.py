import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier

import pytest

from interviewloop.models.base import (
    ChatMessage,
    ModelRequest,
    SpendCapReached,
    UnpricedModel,
    Usage,
)
from interviewloop.models.spend import PriceTable, SpendGuard, SpendLedger

HAIKU = "anthropic:claude-haiku-5-5"
GEMINI = "gemini:gemini-3.1-flash-lite"
NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def request(max_output: int = 1000, prompt: str = "x" * 4000) -> ModelRequest:
    return ModelRequest(
        system="",
        messages=[ChatMessage(role="user", content=prompt)],
        max_output_tokens=max_output,
    )


def guard(path: Path, cap: float, now: datetime = NOW) -> SpendGuard:
    return SpendGuard(SpendLedger(path), PriceTable.load(), cap, clock=lambda: now)


def test_cost_of_a_haiku_call_matches_the_price_sheet(tmp_path: Path) -> None:
    prices = PriceTable.load()
    price = prices.get(HAIKU)
    assert price is not None
    # 10,000 in at $0.10 per million plus 2,000 out at $0.50 per million is $0.002.
    assert price.cost_micro(Usage(input_tokens=10_000, output_tokens=2_000)) == 2000
    long = price.cost_micro(Usage(input_tokens=200_000, output_tokens=1_000))
    assert long == 200_000 * 0.5 + 1_000 * 2.5


def test_a_call_that_fits_passes_and_the_next_is_refused(tmp_path: Path) -> None:
    # Worst case of request(): 1,001 in and 1,000 out is about $0.0006. Cap it just above one call.
    g = guard(tmp_path / "s.db", cap=0.001)
    g.check(HAIKU, request())
    g.record(HAIKU, Usage(input_tokens=1001, output_tokens=1000))
    with pytest.raises(SpendCapReached):
        g.check(HAIKU, request())


def test_free_models_are_never_refused_even_at_cap_zero(tmp_path: Path) -> None:
    g = guard(tmp_path / "s.db", cap=0)
    g.check(GEMINI, request(max_output=1_000_000))


def test_paid_model_is_refused_at_cap_zero(tmp_path: Path) -> None:
    with pytest.raises(SpendCapReached):
        guard(tmp_path / "s.db", cap=0).check(HAIKU, request())


def test_unknown_model_is_refused(tmp_path: Path) -> None:
    with pytest.raises(UnpricedModel):
        guard(tmp_path / "s.db", cap=5).check("anthropic:claude-new-model", request())


def test_total_survives_a_restart(tmp_path: Path) -> None:
    path = tmp_path / "s.db"
    guard(path, 5).record(HAIKU, Usage(input_tokens=100_000, output_tokens=0))
    assert guard(path, 5).month_total_usd() == pytest.approx(0.01)


def test_a_new_month_starts_at_zero(tmp_path: Path) -> None:
    path = tmp_path / "s.db"
    guard(path, 5, NOW).record(HAIKU, Usage(input_tokens=100_000, output_tokens=0))
    january = datetime(2027, 1, 2, tzinfo=UTC)
    assert guard(path, 5, january).month_total_usd() == 0


def test_a_ledger_saved_by_an_older_version_still_counts(tmp_path: Path) -> None:
    path = tmp_path / "s.db"
    with closing(sqlite3.connect(path)) as con, con:
        con.execute(
            "CREATE TABLE spend (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, "
            "spec TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, "
            "cost_micro INTEGER NOT NULL)"
        )
        con.execute(
            "INSERT INTO spend (at, spec, input_tokens, output_tokens, cost_micro) "
            "VALUES (?, ?, 4000, 1000, 900)",
            (NOW.isoformat(), HAIKU),
        )
    g = guard(path, cap=0.001)
    assert g.month_total_usd() == pytest.approx(0.0009)
    with pytest.raises(SpendCapReached):
        g.reserve(HAIKU, request())
    g.reserve(HAIKU, request(max_output=100, prompt="hi"))


def test_guards_that_reserve_at_the_same_moment_never_pass_the_cap(tmp_path: Path) -> None:
    # Worst case of request() is 600 micro-USD, so three of the eight fit under 2,000.
    path, start = tmp_path / "s.db", Barrier(8)
    guards = [guard(path, cap=0.002) for _ in range(8)]

    def reserve(g: SpendGuard) -> bool:
        start.wait()
        try:
            g.reserve(HAIKU, request())
        except SpendCapReached:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(reserve, guards)) == 3
    assert guards[0].month_total_usd() == pytest.approx(0.0018)


def test_a_reservation_becomes_the_real_cost_once_known(tmp_path: Path) -> None:
    g = guard(tmp_path / "s.db", cap=5)
    held = g.reserve(HAIKU, request())
    assert g.month_total_usd() == pytest.approx(0.0006)
    held.settle(Usage(input_tokens=1000, output_tokens=200))
    assert g.month_total_usd() == pytest.approx(0.0002)


def test_a_reservation_counts_against_the_app_guard_too(tmp_path: Path) -> None:
    run, app = guard(tmp_path / "run.db", cap=5), guard(tmp_path / "app.db", cap=0.001)
    run.app = app
    run.reserve(HAIKU, request()).settle(Usage(input_tokens=1000, output_tokens=1000))
    assert app.month_total_usd() == run.month_total_usd() == pytest.approx(0.0006)
    # The app has no room for a second call, so nothing is held in either ledger.
    with pytest.raises(SpendCapReached):
        run.reserve(HAIKU, request())
    assert app.month_total_usd() == run.month_total_usd() == pytest.approx(0.0006)


def test_reserving_a_free_model_passes_at_cap_zero(tmp_path: Path) -> None:
    g = guard(tmp_path / "s.db", cap=0)
    g.reserve(GEMINI, request(max_output=1_000_000))
    assert g.month_total_usd() == 0


def test_reserving_an_unknown_model_is_refused(tmp_path: Path) -> None:
    with pytest.raises(UnpricedModel):
        guard(tmp_path / "s.db", cap=5).reserve("anthropic:claude-new-model", request())
