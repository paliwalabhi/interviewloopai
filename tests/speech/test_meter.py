"""Speech shares the monthly cap: usage is counted, and a paid session the cap cannot cover is
refused before it starts."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from interviewloop.speech.meter import AUDIO_TOKENS_PER_SECOND, SpeechMeter, speech_price

from interviewloop.models.base import SpendCapReached, UnpricedModel, Usage
from interviewloop.models.spend import PriceTable, SpendGuard, SpendLedger

SPEC = "gemini:gemini-transcribe-live-1"
NOW = datetime(2026, 12, 21, 12, tzinfo=UTC)


def guard(tmp_path: Path, cap: float) -> SpendGuard:
    return SpendGuard(SpendLedger(tmp_path / "spend.db"), PriceTable.load(), cap, clock=lambda: NOW)


def test_both_speech_models_are_priced_free_and_paid() -> None:
    prices = PriceTable.load()
    for spec in (SPEC, "gemini:gemini-3.8-live"):
        assert speech_price(prices, spec, paid=False).is_free
        assert not speech_price(prices, spec, paid=True).is_free
    with pytest.raises(UnpricedModel):
        speech_price(prices, "gemini:not-a-speech-model", paid=True)


def test_the_cap_refuses_a_paid_session_it_cannot_cover(tmp_path: Path) -> None:
    prices = PriceTable.load()
    paid = SpeechMeter(guard(tmp_path, cap=0.001), SPEC, speech_price(prices, SPEC, paid=True))
    with pytest.raises(SpendCapReached):
        paid.check_session(seconds=55 * 60)
    free = SpeechMeter(guard(tmp_path, cap=0.0), SPEC, speech_price(prices, SPEC, paid=False))
    free.check_session(seconds=55 * 60)  # free speech always passes


def test_reported_usage_is_recorded_at_the_paid_price(tmp_path: Path) -> None:
    prices = PriceTable.load()
    price = speech_price(prices, SPEC, paid=True)
    spend = guard(tmp_path, cap=30)
    meter = SpeechMeter(spend, SPEC, price)
    meter.record(Usage(input_tokens=1_000_000, output_tokens=0))
    assert spend.month_total_usd() == pytest.approx(price.input_per_million)


def test_audio_with_no_reported_usage_counts_25_tokens_a_second(tmp_path: Path) -> None:
    assert AUDIO_TOKENS_PER_SECOND == 25
    prices = PriceTable.load()
    price = speech_price(prices, SPEC, paid=True)
    spend = guard(tmp_path, cap=30)
    meter = SpeechMeter(spend, SPEC, price)
    meter.audio_in(seconds=40)
    meter.record(Usage(input_tokens=600, output_tokens=0))  # the service reported part of it
    meter.close()
    expected = price.cost_micro(Usage(input_tokens=1000, output_tokens=0)) / 1_000_000
    assert spend.month_total_usd() == pytest.approx(expected)
