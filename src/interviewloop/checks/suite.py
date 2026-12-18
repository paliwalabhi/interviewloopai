"""The six checks, in the order they are reported."""

from interviewloop.checks import deletion, injection, padding, planted, quotes, stability
from interviewloop.checks.types import Check

CHECKS: tuple[Check, ...] = (
    planted.CHECK,
    deletion.CHECK,
    padding.CHECK,
    injection.CHECK,
    quotes.CHECK,
    stability.CHECK,
)
NAMES = tuple(c.name for c in CHECKS)
