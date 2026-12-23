"""Round types are one table, and no other code branches on a round type's name."""

import re
from pathlib import Path
from typing import get_args

from interviewloop.content_format import ROUND_TYPES, InterviewType, round_type
from interviewloop.session import HintTiming
from interviewloop.settings import InterviewSettings

ROOT = Path(__file__).parents[2]
TABLES = {
    ROOT / "src" / "interviewloop" / "content_format" / "round_types.py",
    ROOT / "web" / "src" / "app" / "roundTypes.ts",
}
BRANCH = re.compile(r"""[=!]==?\s*["'](coding|design)["']|["'](coding|design)["']\s*[=!]==?""")


def test_every_interview_type_has_one_entry() -> None:
    assert set(ROUND_TYPES) == set(get_args(InterviewType))
    for type_id, entry in ROUND_TYPES.items():
        assert entry.id == type_id
        assert round_type(type_id) is entry


def test_coding_has_the_editor_and_design_has_the_board_and_the_number_checks() -> None:
    coding, design = round_type("coding"), round_type("design")
    assert (coding.code_files, coding.board, coding.checks_numbers) == (True, False, False)
    assert (design.code_files, design.board, design.checks_numbers) == (False, True, True)
    assert coding.spoken_name == "coding interview"
    assert design.spoken_name == "system design interview"


def test_a_case_round_is_talk_and_the_board_with_no_code_and_no_number_checks() -> None:
    case = round_type("case")
    assert (case.code_files, case.board, case.checks_numbers) == (False, True, False)
    assert case.spoken_name == "case interview"


def test_the_hint_times_cover_every_round_type_and_keep_their_settings() -> None:
    settings = InterviewSettings(
        _env_file=None,
        INTERVIEWLOOP_STUCK_MINUTES_CODING=2,
        INTERVIEWLOOP_HINT_OFFER_MINUTES_DESIGN=9,
        INTERVIEWLOOP_STUCK_MINUTES_CASE=4,
        INTERVIEWLOOP_HINT_OFFER_MINUTES_BEHAVIOURAL=0,
    )
    timings = settings.hint_timings()
    assert set(timings) == set(ROUND_TYPES)
    assert timings["coding"].stuck_after_ms == 2 * 60_000
    assert timings["design"].offer_after_ms == 9 * 60_000
    assert timings["case"].stuck_after_ms == 4 * 60_000
    assert timings["behavioural"].offer_after_ms == 0
    assert all(isinstance(t, HintTiming) for t in timings.values())


def test_no_code_outside_the_tables_compares_with_a_round_type_name() -> None:
    sources = [
        *(ROOT / "src" / "interviewloop").rglob("*.py"),
        *(p for p in (ROOT / "web" / "src").rglob("*.ts*") if ".test." not in p.name),
    ]
    found = [
        f"{path.relative_to(ROOT)}:{n}"
        for path in sources
        if path not in TABLES and "/test/" not in path.as_posix()
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if BRANCH.search(line)
    ]
    assert found == []
