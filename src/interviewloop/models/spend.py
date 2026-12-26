"""Prices, the spend ledger and the monthly cap."""

import sqlite3
import tomllib
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from interviewloop.models.base import ModelRequest, SpendCapReached, UnpricedModel, Usage

CHARS_PER_TOKEN = 4
MICRO = 1_000_000


class Price(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    input_per_million: float
    output_per_million: float
    # Haiku 5.5 charges more once a prompt passes 100K tokens.
    long_over_tokens: int | None = None
    long_input_per_million: float | None = None
    long_output_per_million: float | None = None

    @property
    def is_free(self) -> bool:
        return self.input_per_million == 0 and self.output_per_million == 0

    def cost_micro(self, usage: Usage) -> int:
        """Cost in millionths of a US dollar. One USD-per-million price is one micro-USD a token."""
        rate_in, rate_out = self.input_per_million, self.output_per_million
        if (
            self.long_over_tokens is not None
            and usage.input_tokens > self.long_over_tokens
            and self.long_input_per_million is not None
            and self.long_output_per_million is not None
        ):
            rate_in, rate_out = self.long_input_per_million, self.long_output_per_million
        return round(usage.input_tokens * rate_in + usage.output_tokens * rate_out)


class PriceTable:
    def __init__(
        self, prices: dict[str, Price], paid_speech: dict[str, Price] | None = None
    ) -> None:
        self._prices = prices
        self._paid_speech = paid_speech or {}

    @classmethod
    def load(cls) -> "PriceTable":
        text = resources.files("interviewloop.models").joinpath("prices.toml").read_text("utf-8")
        raw = tomllib.loads(text)
        return cls(
            {spec: Price.model_validate(row) for spec, row in raw["models"].items()},
            {spec: Price.model_validate(row) for spec, row in raw.get("paid_speech", {}).items()},
        )

    def get(self, spec: str) -> Price | None:
        return self._prices.get(spec)

    def paid_speech(self, spec: str) -> Price | None:
        """The price of a speech model on a paid key."""
        return self._paid_speech.get(spec)


def estimate_input_tokens(request: ModelRequest) -> int:
    chars = len(request.system) + sum(len(m.content) for m in request.messages)
    return chars // CHARS_PER_TOKEN + 1


def worst_case_usage(request: ModelRequest) -> Usage:
    """The most a call can be billed: its prompt and every output token it may use."""
    return Usage(
        input_tokens=estimate_input_tokens(request), output_tokens=request.max_output_tokens
    )


class SpendLedger:
    """One row per paid or free call, in its own SQLite file.

    A model call's row is written before the call, at its worst case, and updated afterwards.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        with self._connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS spend ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, spec TEXT NOT NULL, "
                "input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, "
                "cost_micro INTEGER NOT NULL)"
            )

    def _connect(self) -> "closing[sqlite3.Connection]":
        return closing(sqlite3.connect(self._path))

    def record(self, at: datetime, spec: str, usage: Usage, cost_micro: int) -> None:
        with self._connect() as con, con:
            con.execute(
                "INSERT INTO spend (at, spec, input_tokens, output_tokens, cost_micro) "
                "VALUES (?, ?, ?, ?, ?)",
                (at.isoformat(), spec, usage.input_tokens, usage.output_tokens, cost_micro),
            )

    def reserve(
        self, at: datetime, spec: str, usage: Usage, cost_micro: int, cap_micro: int
    ) -> int | None:
        """Add a row if the month stays within the cap, and return its id. None if it does not."""
        with self._connect() as con, con:
            # Takes the write lock first, so no other call or process adds a row after the sum.
            con.execute("BEGIN IMMEDIATE")
            if cost_micro and _month_total_micro(con, at) + cost_micro > cap_micro:
                return None
            return con.execute(
                "INSERT INTO spend (at, spec, input_tokens, output_tokens, cost_micro) "
                "VALUES (?, ?, ?, ?, ?)",
                (at.isoformat(), spec, usage.input_tokens, usage.output_tokens, cost_micro),
            ).lastrowid

    def settle(self, row_id: int, usage: Usage, cost_micro: int) -> None:
        with self._connect() as con, con:
            con.execute(
                "UPDATE spend SET input_tokens = ?, output_tokens = ?, cost_micro = ? WHERE id = ?",
                (usage.input_tokens, usage.output_tokens, cost_micro, row_id),
            )

    def release(self, row_id: int) -> None:
        with self._connect() as con, con:
            con.execute("DELETE FROM spend WHERE id = ?", (row_id,))

    def month_total_micro(self, now: datetime) -> int:
        with self._connect() as con:
            return _month_total_micro(con, now)


def _month_total_micro(con: sqlite3.Connection, now: datetime) -> int:
    start = now.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    row = con.execute(
        "SELECT COALESCE(SUM(cost_micro), 0) FROM spend WHERE at >= ?", (start.isoformat(),)
    ).fetchone()
    return int(row[0])


@dataclass(frozen=True)
class Reservation:
    """The worst case of one call, held in the ledger until ``settle`` gives its real usage.

    A call that is cancelled or fails is never settled, because the provider may have billed it.
    """

    ledger: SpendLedger
    row_id: int
    price: Price
    app: "Reservation | None"

    def settle(self, usage: Usage) -> None:
        """Replace the worst case. A count of 0 means it was not reported, so nothing changes."""
        if usage.input_tokens == 0 or usage.output_tokens == 0:
            return
        self.ledger.settle(self.row_id, usage, self.price.cost_micro(usage))
        if self.app is not None:
            self.app.settle(usage)


class SpendGuard:
    # A second guard whose cap also applies to ``reserve``. The live checks set it.
    app: "SpendGuard | None" = None

    def __init__(
        self,
        ledger: SpendLedger,
        prices: PriceTable,
        cap_usd: float,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._ledger = ledger
        self._prices = prices
        self._cap_micro = round(cap_usd * MICRO)
        self._clock = clock

    def _price(self, spec: str) -> Price:
        price = self._prices.get(spec)
        if price is None:
            raise UnpricedModel(f"{spec} is not in prices.toml, so it is refused")
        return price

    def reserve(self, spec: str, request: ModelRequest) -> Reservation:
        """Hold the worst case of a call, or refuse it if the month could pass the cap.

        The check and the write are one transaction. Free models always pass.
        """
        price = self._price(spec)
        usage = worst_case_usage(request)
        row_id = self._ledger.reserve(
            self._clock(), spec, usage, price.cost_micro(usage), self._cap_micro
        )
        if row_id is None:
            raise SpendCapReached(f"a call to {spec} could pass the monthly cap")
        if self.app is None:
            return Reservation(self._ledger, row_id, price, None)
        try:
            held = self.app.reserve(spec, request)
        except SpendCapReached:
            self._ledger.release(row_id)
            raise
        return Reservation(self._ledger, row_id, price, held)

    def check(self, spec: str, request: ModelRequest) -> None:
        """Refuse a call that could take the month past the cap. Free models always pass."""
        price = self._price(spec)
        if price.is_free:
            return
        self.check_priced(spec, price, worst_case_usage(request))

    def check_priced(self, spec: str, price: Price, usage: Usage) -> None:
        """Refuse what could take the month past the cap, at this price. Free always passes."""
        if price.is_free:
            return
        if (
            self._ledger.month_total_micro(self._clock()) + price.cost_micro(usage)
            > self._cap_micro
        ):
            raise SpendCapReached(f"a call to {spec} could pass the monthly cap")

    def record(self, spec: str, usage: Usage) -> None:
        price = self._prices.get(spec)
        cost = price.cost_micro(usage) if price else 0
        self._ledger.record(self._clock(), spec, usage, cost)

    def record_priced(self, spec: str, price: Price, usage: Usage) -> None:
        self._ledger.record(self._clock(), spec, usage, price.cost_micro(usage))

    def month_total_usd(self) -> float:
        return self._ledger.month_total_micro(self._clock()) / MICRO
