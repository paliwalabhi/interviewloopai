"""The round types. Code asks this table what a round needs, never the type's name."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from interviewloop.content_format.models import InterviewType, PyodidePackage

CodeLanguage = Literal["python", "sql"]


@dataclass(frozen=True)
class RoundType:
    id: InterviewType
    # How the silent listener's prompt names the interview, as in "a spoken coding interview".
    spoken_name: str
    # The problem folder has a starter file and tests_visible.py, and the page shows the editor.
    # A round without them must have neither.
    code_files: bool
    # The page shows the diagram board.
    board: bool
    # Each candidate turn is checked for stated numbers, against the reference ranges.
    checks_numbers: bool
    # The language the candidate writes in the editor, or None for a round with no code.
    code_language: CodeLanguage | None = None
    # Pyodide packages every problem of this round type must name in `packages`.
    packages: tuple[PyodidePackage, ...] = ()

    @property
    def starter_file(self) -> str | None:
        """The file the editor opens on: starter.py for Python, starter.sql for SQL."""
        if self.code_language is None:
            return None
        return "starter.py" if self.code_language == "python" else "starter.sql"

    @property
    def data_file(self) -> str | None:
        """The tables an SQL query runs on, which the candidate also sees."""
        return "data.sql" if self.code_language == "sql" else None


ROUND_TYPES: Mapping[InterviewType, RoundType] = {
    "coding": RoundType(
        id="coding",
        spoken_name="coding interview",
        code_files=True,
        board=False,
        checks_numbers=False,
        code_language="python",
    ),
    "design": RoundType(
        id="design",
        spoken_name="system design interview",
        code_files=False,
        board=True,
        checks_numbers=True,
    ),
    # Product, metrics and analytics cases: a conversation with the board. The stated number
    # check reads system design turns, so a case problem has no reference ranges.
    "case": RoundType(
        id="case",
        spoken_name="case interview",
        code_files=False,
        board=True,
        checks_numbers=False,
    ),
    # One past situation at a time, talked through. Nothing to code or draw.
    "behavioural": RoundType(
        id="behavioural",
        spoken_name="behavioural interview",
        code_files=False,
        board=False,
        checks_numbers=False,
    ),
    # A query written in SQL and run on DuckDB in the browser, on the problem's own tables. The
    # tests stay Python: they get the query and a helper that runs SQL on those tables.
    "sql": RoundType(
        id="sql",
        spoken_name="SQL interview",
        code_files=True,
        board=False,
        checks_numbers=False,
        code_language="sql",
        packages=("duckdb",),
    ),
}


def round_type(type_id: InterviewType) -> RoundType:
    return ROUND_TYPES[type_id]
