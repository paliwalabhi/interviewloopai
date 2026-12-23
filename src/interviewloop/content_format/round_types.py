"""The round types. Code asks this table what a round needs, never the type's name."""

from collections.abc import Mapping
from dataclasses import dataclass

from interviewloop.content_format.models import InterviewType


@dataclass(frozen=True)
class RoundType:
    id: InterviewType
    # How the silent listener's prompt names the interview, as in "a spoken coding interview".
    spoken_name: str
    # The problem folder has starter.py and tests_visible.py, and the page shows the editor.
    # A round without them must have neither.
    code_files: bool
    # The page shows the diagram board.
    board: bool
    # Each candidate turn is checked for stated numbers, against the reference ranges.
    checks_numbers: bool


ROUND_TYPES: Mapping[InterviewType, RoundType] = {
    "coding": RoundType(
        id="coding",
        spoken_name="coding interview",
        code_files=True,
        board=False,
        checks_numbers=False,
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
}


def round_type(type_id: InterviewType) -> RoundType:
    return ROUND_TYPES[type_id]
