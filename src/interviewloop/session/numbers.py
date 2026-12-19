"""Reading numbers out of a turn. Code uses this to check what a model says the candidate stated.

A number counts as written in a turn if the turn has it in digits ("5", "18,000", "2.6 million",
"5k") or in words ("five thousand").
"""

import re
from collections.abc import Iterator
from math import isclose

_SUFFIX = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9}
_DIGITS = re.compile(
    r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)\s?(%|k\b|m\b|b\b|thousand\b"
    r"|million\b|billion\b)?",
    re.IGNORECASE,
)
_UNITS = {
    **{w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())},
    **{
        w: i + 11
        for i, w in enumerate(
            "eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
        )
    },
}
_TENS = {
    w: (i + 2) * 10
    for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())
}
_WORDS = re.compile(r"[a-z]+(?:-[a-z]+)?", re.IGNORECASE)


def _number_words(text: str) -> Iterator[float]:
    """Values written in words: "five", "twenty-five", "five thousand", "two hundred"."""
    total, current, seen = 0.0, 0.0, False
    tokens = [t for w in _WORDS.findall(text.lower()) for t in w.split("-")] + ["."]
    for word in tokens:
        if word in _UNITS:
            current += _UNITS[word]
        elif word in _TENS:
            current += _TENS[word]
        elif word == "hundred" and seen:
            current *= 100
        elif word in ("thousand", "million", "billion") and seen:
            total += current * _SUFFIX[word]
            current = 0.0
            continue
        elif word == "and" and seen:
            continue
        else:
            if seen:
                yield total + current
            total, current, seen = 0.0, 0.0, False
            continue
        seen = True


def numbers_in(text: str) -> list[float]:
    """Every value the text writes, as a number. A "5k" is 5000 and a "40%" is 40."""
    found: list[float] = []
    for match in _DIGITS.finditer(text):
        value = float(match.group(1).replace(",", ""))
        suffix = (match.group(2) or "").lower()
        found.append(value)
        if suffix in _SUFFIX:
            found.append(value * _SUFFIX[suffix])
    found.extend(_number_words(text))
    return found


def occurs_in(value: float, text: str) -> bool:
    return any(isclose(value, n, rel_tol=1e-3, abs_tol=1e-9) for n in numbers_in(text))


def may_hold_number(text: str) -> bool:
    """A cheap test that saves a model call: a digit or a number word."""
    return bool(numbers_in(text))
