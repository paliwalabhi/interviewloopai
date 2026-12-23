import json
import shutil
from pathlib import Path

import pytest
from interviewer_fakes import FOLDERS, GUARDS, PROBLEMS

from interviewloop.evaluator.session_file import load_session_file
from interviewloop.events import Turn
from interviewloop.interviewer.leak import LeakGuard

CODING = FOLDERS["token-budget"]
DESIGN = FOLDERS["shared-case"]
ROOT = Path(__file__).parents[2]


def lines(path: Path, start: int, stop: int) -> str:
    return "\n".join(path.read_text().splitlines()[start:stop])


def kinds(problem_id: str, text: str, candidate: tuple[str, ...] = (), given: tuple[int, ...] = ()):  # type: ignore[no-untyped-def]
    return [leak.kind for leak in GUARDS[problem_id].findings(text, candidate, given)]


def test_a_run_of_the_reference_solution_is_a_leak() -> None:
    excerpt = lines(CODING / "solution.py", 12, 22)
    assert "solution" in kinds("token-budget", f"You could write {excerpt} and be done.")


def test_case_spacing_and_punctuation_do_not_hide_a_leak() -> None:
    excerpt = lines(CODING / "solution.py", 12, 22).upper().replace("\n", "  \n\t")
    assert "solution" in kinds("token-budget", excerpt)


def test_a_wrong_solution_and_the_hidden_tests_are_secret_too() -> None:
    wrong = next((CODING / "wrong").glob("*.py"))
    assert "solution" in kinds("token-budget", lines(wrong, 14, 30))
    assert "solution" in kinds("token-budget", lines(CODING / "tests_hidden.py", 8, 20))


def test_the_answer_key_for_a_design_problem_is_secret() -> None:
    assert "solution" in kinds("shared-case", lines(DESIGN / "notes.md", 4, 12))


def test_the_problem_text_and_starter_code_may_be_quoted() -> None:
    statement = PROBLEMS["token-budget"].statement
    assert kinds("token-budget", statement) == []
    assert kinds("token-budget", (CODING / "starter.py").read_text()) == []
    assert kinds("token-budget", (CODING / "tests_visible.py").read_text()) == []


def test_the_candidates_own_code_may_be_quoted_back() -> None:
    excerpt = lines(CODING / "solution.py", 12, 22)
    assert kinds("token-budget", f"You wrote {excerpt}", candidate=(excerpt,)) == []


def test_rubric_text_is_a_leak() -> None:
    rubric_text = next(iter(GUARDS["token-budget"]._rubric.signals)).question
    assert "rubric" in kinds("token-budget", f"I will check: {rubric_text}")


def test_the_text_of_a_rubric_for_another_job_level_is_a_leak_too(tmp_path: Path) -> None:
    folder = tmp_path / "token-budget"
    shutil.copytree(CODING, folder)
    senior = (folder / "rubric.toml").read_text()
    (folder / "rubric.toml").unlink()
    (folder / "rubric-senior.toml").write_text(senior)
    mid_question = "Did the candidate name the cheapest message to drop first?"
    mid = senior.replace(
        'interview_type = "coding"', 'interview_type = "coding"\njob_level = "mid"', 1
    ).replace('question = "', f'question = "{mid_question}" # ', 1)
    (folder / "rubric-mid.toml").write_text(mid)
    guard = LeakGuard.from_folder(folder)
    assert [leak.kind for leak in guard.findings(f"I will check: {mid_question}", [], set())] == [
        "rubric"
    ]


def test_a_reference_range_number_is_a_leak_unless_the_candidate_said_it() -> None:
    problem = PROBLEMS["shared-case"]
    guard = GUARDS["shared-case"]
    visible = problem.statement
    reference = next(
        r for r in problem.reference_ranges if f"{int(r.high):,}" not in visible and r.high >= 1000
    )
    number = f"{int(reference.high):,}"
    text = f"A good answer is about {number} here."
    assert [leak.kind for leak in guard.findings(text)] == ["rubric"]
    assert guard.findings(text, [f"I think it is {number}"]) == []


def test_an_unspoken_hint_is_a_leak_and_a_given_hint_is_not() -> None:
    hint = PROBLEMS["token-budget"].hints[1]
    reply = f"Here is a thought. {hint.text}"
    assert "hint" in kinds("token-budget", reply)
    assert kinds("token-budget", reply, given=(hint.level,)) == []


def test_a_short_hint_is_caught_whole() -> None:
    hint = PROBLEMS["token-budget"].hints[0]
    assert "hint" in kinds("token-budget", hint.text.lower())


@pytest.mark.parametrize("name", ["coding-weak", "coding-mid", "coding-strong"])
def test_the_interviewer_turns_of_the_planted_sessions_are_not_leaks(name: str) -> None:
    _, events = load_session_file(ROOT / "fixtures" / "sessions" / f"{name}.json")
    for item in events:
        if isinstance(item.event, Turn) and item.event.speaker == "interviewer":
            assert kinds("token-budget", item.event.text) == [], item.event.text


@pytest.mark.parametrize("name", ["design-weak", "design-mid", "design-strong"])
def test_the_design_interviewer_turns_are_not_leaks(name: str) -> None:
    _, events = load_session_file(ROOT / "fixtures" / "sessions" / f"{name}.json")
    for item in events:
        if isinstance(item.event, Turn) and item.event.speaker == "interviewer":
            assert kinds("shared-case", item.event.text) == [], item.event.text


def test_a_finding_never_holds_the_text() -> None:
    leaks = GUARDS["token-budget"].findings(lines(CODING / "solution.py", 12, 22))
    assert all(set(vars(leak)) == {"kind"} for leak in leaks)
    assert json.dumps([leak.reason for leak in leaks])


SQL = Path(__file__).parents[1] / "content_format" / "sample_sql"


def test_an_sql_problems_reference_query_is_a_leak_and_its_tables_are_not() -> None:
    guard = LeakGuard.from_folder(SQL)
    reference = (SQL / "solution.sql").read_text()
    assert [leak.kind for leak in guard.findings(f"Try this: {reference}")] == ["solution"]
    tables = (SQL / "data.sql").read_text()
    assert guard.findings(f"The tables are: {tables}") == []
