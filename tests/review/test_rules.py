"""The rule checker and the ``interviewloop review`` command (``docs/content-review.md``)."""

import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from interviewloop.cli import main
from interviewloop.review import Finding, review_folder

# Five unlike questions, one per dimension, that no rule flags.
CLEAN = (
    "Did the candidate ask who will use the service?",
    "Did the candidate estimate the daily request volume with the steps shown?",
    "Did the candidate draw the path of one message from client to store?",
    "Did the candidate name a failure mode and its mitigation?",
    "Did the candidate propose a metric for judging answer quality?",
)
EXTRA = (
    "Did the candidate mention a budget in dollars?",
    "Did the candidate write a test for an empty list?",
    "Did the candidate pick a database, giving one reason?",
    "Did the candidate summarise the plan at the end?",
)


def write_problem(
    folder: Path,
    questions: Sequence[str] = CLEAN,
    *,
    dimensions: int = 5,
    hint: str = "Think about what happens when the queue fills up.",
    rubric_files: dict[str, str] | None = None,
) -> Path:
    """A problem folder. Signal ``s<i>`` sits in dimension ``d<i>``, wrapping round."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "problem.toml").write_text(
        f"""
id = "demo"
title = "Demo"
interview_type = "design"
version = "1"
source = "original"
licence = "MIT"
statement = "Design a queue."
[[stages]]
id = "requirements"
name = "Requirements"
minutes = 10
goal = "Agree the scope."
[[hints]]
level = 1
text = {json.dumps(hint)}
""",
        encoding="utf-8",
    )
    count = max(len(questions), dimensions)
    asked = [*questions, *EXTRA][:count]
    for name, level in (rubric_files or {"rubric.toml": "senior"}).items():
        parts = [
            f'id = "demo-rubric"\nproblem_id = "demo"\ninterview_type = "design"\n'
            f'version = "1"\njob_level = "{level}"\n'
        ]
        parts += [f'[[dimensions]]\nid = "d{d}"\nname = "D{d}"\n' for d in range(dimensions)]
        parts += [
            f'[[signals]]\nid = "s{i}"\ndimension = "d{i % dimensions}"\n'
            f'question = {json.dumps(q)}\nweight = "core"\n'
            for i, q in enumerate(asked)
        ]
        (folder / name).write_text("".join(parts), encoding="utf-8")
    return folder


def found(folder: Path, rule: str) -> list[Finding]:
    return [f for f in review_folder(folder) if f.rule == rule]


def with_first(question: str) -> tuple[str, ...]:
    return (question, *CLEAN[1:])


def test_a_clean_folder_has_no_findings(tmp_path: Path) -> None:
    assert review_folder(write_problem(tmp_path)) == []


@pytest.mark.parametrize(
    "question",
    [
        "Did the candidate explain the queue well?",
        "Did the candidate give a good estimate?",
        "Did the candidate clearly state the goal?",
        "Did the candidate pick an appropriate store?",
    ],
)
def test_a_vague_word_is_an_error(tmp_path: Path, question: str) -> None:
    [finding] = found(write_problem(tmp_path, with_first(question)), "vague-word")
    assert (finding.severity, finding.file, finding.target) == ("error", "rubric.toml", "s0")


def test_as_well_as_is_not_vague(tmp_path: Path) -> None:
    question = "Did the candidate cover reads as well as writes for goodput?"
    assert found(write_problem(tmp_path, with_first(question)), "vague-word") == []


@pytest.mark.parametrize(
    "question",
    [
        "Does the candidate understand backpressure?",
        "Does the candidate know the time cost?",
        "Is the candidate aware of retries?",
        "Did the candidate show awareness of cost?",
    ],
)
def test_an_unobservable_verb_is_an_error(tmp_path: Path, question: str) -> None:
    [finding] = found(write_problem(tmp_path, with_first(question)), "unobservable-verb")
    assert (finding.severity, finding.target) == ("error", "s0")


def test_known_unknown_and_context_aware_are_observable(tmp_path: Path) -> None:
    question = "Did the candidate list known and unknown limits of a context-aware cache?"
    assert found(write_problem(tmp_path, with_first(question)), "unobservable-verb") == []


def test_two_near_identical_questions_are_an_error(tmp_path: Path) -> None:
    questions = (*CLEAN[:4], "Did the candidate name one failure mode and a mitigation?")
    [finding] = found(write_problem(tmp_path, questions), "near-duplicate")
    assert (finding.severity, finding.target) == ("error", "s4")
    assert "s3" in finding.message


def test_questions_that_share_only_their_opening_are_not_duplicates(tmp_path: Path) -> None:
    assert found(write_problem(tmp_path), "near-duplicate") == []


@pytest.mark.parametrize(
    "hint",
    ["Remember to name a failure mode: " + CLEAN[3], "This is what s3 is about."],
)
def test_a_hint_holding_rubric_text_is_an_error(tmp_path: Path, hint: str) -> None:
    findings = found(write_problem(tmp_path, hint=hint), "hint-leak")
    assert findings
    assert {(f.severity, f.file, f.target) for f in findings} == {
        ("error", "problem.toml", "hint-level-1")
    }


def test_a_hint_with_no_rubric_text_passes(tmp_path: Path) -> None:
    assert found(write_problem(tmp_path), "hint-leak") == []


def test_a_question_that_asks_two_things_is_a_warning(tmp_path: Path) -> None:
    question = "Did the candidate name the parts and say how they scale?"
    [finding] = found(write_problem(tmp_path, with_first(question)), "two-asks")
    assert (finding.severity, finding.target) == ("warning", "s0")


def test_a_list_of_things_is_one_ask(tmp_path: Path) -> None:
    question = "Did the candidate name the reads and writes?"
    assert found(write_problem(tmp_path, with_first(question)), "two-asks") == []


@pytest.mark.parametrize("count", [4, 9])
def test_a_dimension_count_outside_5_to_8_is_a_warning(tmp_path: Path, count: int) -> None:
    [finding] = found(write_problem(tmp_path, dimensions=count), "dimension-count")
    assert (finding.severity, finding.target) == ("warning", "dimensions")


@pytest.mark.parametrize("count", [5, 8])
def test_5_to_8_dimensions_pass(tmp_path: Path, count: int) -> None:
    assert found(write_problem(tmp_path, dimensions=count), "dimension-count") == []


def test_every_rubric_in_the_folder_is_checked(tmp_path: Path) -> None:
    folder = write_problem(
        tmp_path,
        with_first("Did the candidate explain it well?"),
        rubric_files={"rubric-mid.toml": "mid", "rubric-senior.toml": "senior"},
    )
    assert [f.file for f in found(folder, "vague-word")] == [
        "rubric-mid.toml",
        "rubric-senior.toml",
    ]


def test_a_hint_leak_shared_by_two_rubrics_is_reported_once(tmp_path: Path) -> None:
    folder = write_problem(
        tmp_path,
        hint=CLEAN[3],
        rubric_files={"rubric-mid.toml": "mid", "rubric-senior.toml": "senior"},
    )
    assert len(found(folder, "hint-leak")) == 1


def test_the_command_exits_0_with_no_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["review", str(write_problem(tmp_path))]) == 0
    assert capsys.readouterr().out == ""


def test_the_command_exits_0_with_only_warnings_and_prints_a_line_each(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    question = "Did the candidate name the parts and say how they scale?"
    assert main(["review", str(write_problem(tmp_path, with_first(question)))]) == 0
    [line] = capsys.readouterr().out.splitlines()
    assert line.startswith("warning two-asks rubric.toml s0: ")


def test_the_command_exits_1_with_an_error_and_names_the_signal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = write_problem(tmp_path, with_first("Did the candidate explain it well?"))
    assert main(["review", str(folder)]) == 1
    assert capsys.readouterr().out.startswith("error vague-word rubric.toml s0: ")


@pytest.mark.parametrize(
    ("break_folder", "message"),
    [
        (lambda folder: (folder / "problem.toml").unlink(), "problem.toml: file not found"),
        (lambda folder: (folder / "rubric.toml").write_text("id = "), "rubric.toml: not valid"),
        (lambda folder: (folder / "rubric.toml").write_bytes(b"\xff"), "utf-8"),
    ],
)
def test_the_command_reports_a_folder_that_does_not_load(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    break_folder: Callable[[Path], object],
    message: str,
) -> None:
    folder = write_problem(tmp_path)
    break_folder(folder)
    assert main(["review", str(folder)]) == 1
    captured = capsys.readouterr()
    assert message in captured.err and "Traceback" not in captured.err
    assert captured.out == ""


def test_the_server_does_not_import_the_review_package() -> None:
    code = (
        "import sys, interviewloop.main, interviewloop.server\n"
        "sys.exit(any(m.startswith('interviewloop.review') for m in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # noqa: S603
