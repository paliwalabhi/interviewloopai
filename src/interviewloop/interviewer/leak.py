"""Checks an interviewer reply for the solution, the answer key, rubric text and unspoken hints.

A reply leaks when it repeats a run of seven words from something the candidate may not see,
unless the same run is already in the problem statement, the starter code or the candidate's own
words. Reference range numbers and rubric text are caught by ``leaked_strings``. A reworded
solution passes, because the check matches words and not meaning.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from interviewloop.content_format import Problem, Rubric, load_problem_rubrics
from interviewloop.content_format.views import leaked_strings

WINDOW = 7
_WORD = re.compile(r"[a-z0-9_]+")

LeakKind = Literal["solution", "rubric", "hint", "narration"]


@dataclass(frozen=True)
class Leak:
    """What kind of thing leaked. It never holds the text."""

    kind: LeakKind

    @property
    def reason(self) -> str:
        return f"{self.kind}_leak"


def _without_comments(source: str) -> str:
    """Python or SQL without comments, docstrings and strings. They restate the problem, not the
    answer."""
    source = re.sub(r"(?s)(\"\"\".*?\"\"\"|\'\'\'.*?\'\'\')", " ", source)
    source = re.sub(r"#[^\n]*|--[^\n]*", " ", source)
    return re.sub(r"\"[^\"\n]*\"|'[^'\n]*'", " ", source)


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _windows(text: str, size: int = WINDOW) -> set[tuple[str, ...]]:
    words = _words(text)
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def _all_windows(texts: Iterable[str]) -> set[tuple[str, ...]]:
    found: set[tuple[str, ...]] = set()
    for text in texts:
        found |= _windows(text)
    return found


class LeakGuard:
    def __init__(
        self,
        problem: Problem,
        rubric: Rubric,
        secret_texts: Sequence[str] = (),
        allowed_texts: Sequence[str] = (),
        other_rubrics: Sequence[Rubric] = (),
    ) -> None:
        """``secret_texts`` are the solution, the answer key and the tests. ``allowed_texts``
        are what the candidate may see, such as the starter code and the visible tests.
        ``other_rubrics`` are the problem's rubrics for other job levels, which must not leak
        either."""
        self._problem = problem
        self._rubric = rubric
        self._rubrics = (rubric, *other_rubrics)
        stages = [s.goal for s in problem.stages]
        visible = [problem.title, problem.statement, *problem.facts, *stages, *allowed_texts]
        self._allowed = _all_windows(visible)
        self._secret = _all_windows(secret_texts) - self._allowed
        self._hints = {h.level: h.text for h in problem.hints}
        self._visible_text = "\n".join(
            [problem.title, problem.statement, *problem.facts, *allowed_texts]
        )

    @classmethod
    def from_folder(cls, folder: Path) -> "LeakGuard":
        """Read the problem folder as data. Nothing in it is imported or run."""
        problem, rubrics = load_problem_rubrics(folder)
        rubric, *others = rubrics.values()
        secret = [
            _without_comments((folder / name).read_text(encoding="utf-8"))
            for name in ("solution.py", "solution.sql", "tests_hidden.py")
            if (folder / name).is_file()
        ]
        if (folder / "notes.md").is_file():
            secret.append((folder / "notes.md").read_text(encoding="utf-8"))
        secret += [
            _without_comments(p.read_text(encoding="utf-8"))
            for p in sorted((folder / "wrong").glob("*.py"))
        ]
        allowed = [
            _without_comments((folder / name).read_text(encoding="utf-8"))
            for name in ("starter.py", "starter.sql", "data.sql", "tests_visible.py")
            if (folder / name).is_file()
        ]
        return cls(problem, rubric, secret, allowed, others)

    def findings(
        self,
        text: str,
        candidate_texts: Sequence[str] = (),
        given_hint_levels: Iterable[int] = (),
    ) -> list[Leak]:
        """Everything in ``text`` that must not reach the candidate. Empty means it may."""
        candidate = "\n".join(candidate_texts)
        theirs = _windows(candidate)
        mine = _windows(text)
        found: list[Leak] = []

        if (mine & self._secret) - theirs:
            found.append(Leak("solution"))

        seen = self._visible_text + "\n" + candidate
        for rubric in self._rubrics:
            known = set(leaked_strings(seen, self._problem, rubric))
            if set(leaked_strings(text, self._problem, rubric)) - known:
                found.append(Leak("rubric"))
                break

        given = set(given_hint_levels)
        for level, hint in self._hints.items():
            if level in given:
                continue
            size = min(WINDOW, len(_words(hint)))
            if size and (_windows(text, size) & _windows(hint, size)) - _windows(candidate, size):
                found.append(Leak("hint"))
                break
        return found
