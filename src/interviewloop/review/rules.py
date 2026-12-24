"""The fixed rules. Each looks at a problem with one of its rubrics."""

import difflib
import itertools
import re
from collections.abc import Callable, Iterator
from pathlib import Path

from interviewloop.content_format import load_problem_rubrics
from interviewloop.content_format.load import PROBLEM_FILE, RUBRIC_FILE
from interviewloop.content_format.models import Problem, Rubric
from interviewloop.content_format.views import leaked_strings
from interviewloop.review.findings import Finding, Severity

# "as well as" joins two things and sets no bar.
_VAGUE = re.compile(
    r"\b((?<!\bas )well|good|clearly|properly|appropriate\w*|reasonabl\w*|sensibl\w*|"
    r"effective\w*)\b",
    re.IGNORECASE,
)
# Whole words, so that "known limits", "unknown" and "context-aware" pass.
_UNOBSERVABLE = re.compile(
    r"(?<![\w-])(understands?|understanding|knows?|knowing|aware|awareness)\b", re.IGNORECASE
)
_SECOND_ASK = re.compile(r"\band (say|state|name|explain|give|describe|show|how|what|why)\b")
_DUPLICATE_RATIO = 0.75
# docs/rubric-guide.md, "Dimensions".
_MIN_DIMENSIONS, _MAX_DIMENSIONS = 5, 8

# A rule yields (file, target, message) for each fault. ``name`` is the rubric's file.
Check = Callable[[Problem, Rubric, str], Iterator[tuple[str, str, str]]]


def _word_in_question(pattern: re.Pattern[str], complaint: str) -> Check:
    def check(problem: Problem, rubric: Rubric, name: str) -> Iterator[tuple[str, str, str]]:
        for signal in rubric.signals:
            if match := pattern.search(signal.question):
                yield name, signal.id, f"{complaint}: '{match[0]}'"

    return check


def _near_duplicate(problem: Problem, rubric: Rubric, name: str) -> Iterator[tuple[str, str, str]]:
    for first, second in itertools.combinations(rubric.signals, 2):
        matcher = difflib.SequenceMatcher(
            None, first.question.lower(), second.question.lower(), autojunk=False
        )
        if matcher.ratio() > _DUPLICATE_RATIO:
            yield name, second.id, f"asks nearly the same as '{first.id}'"


def _hint_leak(problem: Problem, rubric: Rubric, name: str) -> Iterator[tuple[str, str, str]]:
    for hint in problem.hints:
        for text in leaked_strings(hint.text, problem, rubric):
            yield PROBLEM_FILE, f"hint-level-{hint.level}", f"holds rubric text: '{text}'"


def _dimension_count(problem: Problem, rubric: Rubric, name: str) -> Iterator[tuple[str, str, str]]:
    count = len(rubric.dimensions)
    if not _MIN_DIMENSIONS <= count <= _MAX_DIMENSIONS:
        wanted = f"{_MIN_DIMENSIONS} to {_MAX_DIMENSIONS}"
        yield name, "dimensions", f"{count} dimensions, the rubric guide asks for {wanted}"


RULES: dict[str, tuple[Severity, Check]] = {
    "vague-word": ("error", _word_in_question(_VAGUE, "vague word")),
    "unobservable-verb": (
        "error",
        _word_in_question(_UNOBSERVABLE, "asks what cannot be seen in a transcript"),
    ),
    "near-duplicate": ("error", _near_duplicate),
    "hint-leak": ("error", _hint_leak),
    "two-asks": ("warning", _word_in_question(_SECOND_ASK, "asks two things")),
    "dimension-count": ("warning", _dimension_count),
}


def review_folder(folder: Path) -> list[Finding]:
    """Every rule on every rubric of the problem folder. Raises as the loader does."""
    problem, rubrics = load_problem_rubrics(folder)
    plain = (folder / RUBRIC_FILE).is_file()
    findings: list[Finding] = []
    for level, rubric in rubrics.items():
        name = RUBRIC_FILE if level == "senior" and plain else f"rubric-{level}.toml"
        for rule, (severity, check) in RULES.items():
            findings += [
                Finding(
                    rule=rule,
                    file=file,
                    target=target,
                    message=" ".join(message.split()),
                    severity=severity,
                )
                for file, target, message in check(problem, rubric, name)
            ]
    # A hint is in problem.toml, so two rubrics can find the same fault in it.
    return list(dict.fromkeys(findings))
