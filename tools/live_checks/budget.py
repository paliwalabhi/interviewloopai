"""A spending limit for one paid live check, on top of the app's monthly cap.

The app's cap alone is not enough: it resets each month and sees only calls made through the app.
Each paid check takes ``--max-usd`` and keeps its own spend file, and stops before a call could
take it past the limit.
"""

import argparse
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from interviewloop.cli import Connection
from interviewloop.models.base import ModelRequest, Usage
from interviewloop.models.factory import build_provider, new_client, new_guard
from interviewloop.models.spend import Price, PriceTable, SpendGuard, SpendLedger
from interviewloop.settings import Settings

SPEND_DIR = Path("check-runs/live")


def parser(name: str) -> argparse.ArgumentParser:
    """The arguments every paid check takes."""
    slug = name.replace(" ", "-")
    args = argparse.ArgumentParser(prog=slug)
    args.add_argument("--max-usd", type=float, required=True, help="stop before passing this")
    args.add_argument(
        "--spend-file",
        type=Path,
        default=SPEND_DIR / f"{slug}-spend.db",
        help="this check's own spend ledger",
    )
    return args


class BudgetGuard(SpendGuard):
    """Refuses a call that could pass this check's limit or the app's monthly cap."""

    def __init__(self, ledger: SpendLedger, prices: PriceTable, max_usd: float) -> None:
        super().__init__(ledger, prices, max_usd)
        self.app: SpendGuard | None = None
        self.cap_usd = max_usd

    def check(self, spec: str, request: ModelRequest) -> None:
        super().check(spec, request)
        if self.app is not None:
            self.app.check(spec, request)

    def check_priced(self, spec: str, price: Price, usage: Usage) -> None:
        super().check_priced(spec, price, usage)
        if self.app is not None:
            self.app.check_priced(spec, price, usage)

    def record(self, spec: str, usage: Usage) -> None:
        super().record(spec, usage)
        if self.app is not None:
            self.app.record(spec, usage)

    def record_priced(self, spec: str, price: Price, usage: Usage) -> None:
        super().record_priced(spec, price, usage)
        if self.app is not None:
            self.app.record_priced(spec, price, usage)


def run_guard(max_usd: float, spend_file: Path, app: SpendGuard | None = None) -> BudgetGuard:
    spend_file.parent.mkdir(parents=True, exist_ok=True)
    guard = BudgetGuard(SpendLedger(spend_file), PriceTable.load(), max_usd)
    guard.app = app
    return guard


@asynccontextmanager
async def connect(spec: str, guard: BudgetGuard) -> AsyncIterator[Connection]:
    """The named model only, behind this check's limit and the app's monthly cap."""
    settings = Settings()
    guard.app = new_guard(settings)
    async with new_client() as client:
        yield Connection(
            build_provider(spec, settings, client, guard), guard.month_total_usd, guard.cap_usd
        )


def connector(guard: BudgetGuard) -> Callable[[str], AbstractAsyncContextManager[Connection]]:
    return lambda spec: connect(spec, guard)
