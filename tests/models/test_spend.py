from datetime import UTC, datetime
from pathlib import Path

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
