"""What the commands share."""

import sys
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from interviewloop.models.base import Provider


class Connection:
    """A provider, and a way to read this month's paid spend."""

    def __init__(self, provider: Provider, month_spend_usd: Callable[[], float], cap_usd: float):
        self.provider = provider
        self.month_spend_usd = month_spend_usd
        self.cap_usd = cap_usd


Connect = Callable[[str], AbstractAsyncContextManager[Connection]]


def _say(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def _complain(text: str) -> None:
    sys.stderr.write(text if text.endswith("\n") else text + "\n")
