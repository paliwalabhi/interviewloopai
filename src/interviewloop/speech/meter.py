"""Speech in the spend ledger. It shares the monthly cap with the models."""

import math

from interviewloop.models.base import UnpricedModel, Usage
from interviewloop.models.spend import Price, PriceTable, SpendGuard

# Seconds of audio counted as tokens where the service reports no usage.
AUDIO_TOKENS_PER_SECOND = 25


def speech_price(prices: PriceTable, spec: str, *, paid: bool) -> Price:
    """The price of a speech model, free or paid. A model with no price is refused."""
    price = prices.paid_speech(spec) if paid else prices.get(spec)
    if price is None:
        table = "paid_speech" if paid else "models"
        raise UnpricedModel(f"{spec} is not in the {table} table of prices.toml, so it is refused")
    return price


class SpeechMeter:
    """Records the usage a speech connection reports, and never less than its audio.

    The service reports token counts in some messages. At close, audio that those counts did not
    cover is added at 25 tokens a second, so a paid session is never under-counted.
    """

    def __init__(self, guard: SpendGuard, spec: str, price: Price) -> None:
        self._guard = guard
        self._spec = spec
        self._price = price
        self._reported = Usage(input_tokens=0, output_tokens=0)
        self._seconds_in = 0.0
        self._seconds_out = 0.0

    def check_session(self, seconds: float, *others: "SpeechMeter") -> None:
        """Refuse a session whose audio could take the month past the cap.

        ``others`` run in the same session on the same guard, so their cost is added first.
        """
        meters = (self, *others)
        tokens = math.ceil(seconds * AUDIO_TOKENS_PER_SECOND)
        self._guard.check_priced(
            " + ".join(m._spec for m in meters),
            Price(
                input_per_million=sum(m._price.input_per_million for m in meters),
                output_per_million=sum(m._price.output_per_million for m in meters),
            ),
            Usage(input_tokens=tokens, output_tokens=tokens),
        )

    def record(self, usage: Usage) -> None:
        self._guard.record_priced(self._spec, self._price, usage)
        self._reported = Usage(
            input_tokens=self._reported.input_tokens + usage.input_tokens,
            output_tokens=self._reported.output_tokens + usage.output_tokens,
        )

    def audio_in(self, seconds: float) -> None:
        self._seconds_in += seconds

    def audio_out(self, seconds: float) -> None:
        self._seconds_out += seconds

    def close(self) -> None:
        missing = Usage(
            input_tokens=max(
                0,
                math.ceil(self._seconds_in * AUDIO_TOKENS_PER_SECOND) - self._reported.input_tokens,
            ),
            output_tokens=max(
                0,
                math.ceil(self._seconds_out * AUDIO_TOKENS_PER_SECOND)
                - self._reported.output_tokens,
            ),
        )
        if missing.input_tokens or missing.output_tokens:
            self.record(missing)
        self._seconds_in = self._seconds_out = 0.0
