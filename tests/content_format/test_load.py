from pathlib import Path

import pytest

from interviewloop.content_format import (
    ContentError,
    InterviewType,
    load_pair,
    load_problem,
    load_rubric,
)

SAMPLE = Path(__file__).parent / "sample"


def copy_sample(tmp_path: Path, problem: str | None = None, rubric: str | None = None) -> Path:
    (tmp_path / "problem.toml").write_text(
        problem if problem is not None else (SAMPLE / "problem.toml").read_text()
    )
    (tmp_path / "rubric.toml").write_text(
        rubric if rubric is not None else (SAMPLE / "rubric.toml").read_text()
    )
    return tmp_path


def broken(name: str, old: str, new: str) -> str:
    text = (SAMPLE / name).read_text()
    assert old in text
    return text.replace(old, new, 1)


def test_the_sample_pair_loads() -> None:
    problem, rubric = load_pair(SAMPLE)
    assert problem.id == "sample-coding"
    assert [s.id for s in problem.stages] == ["clarify", "code"]
    assert [h.level for h in problem.hints] == [1, 2]
    assert rubric.version == "1"
    assert [d.id for d in rubric.dimensions] == ["problem_solving", "correctness"]
    assert len(rubric.signals) == 3
    assert rubric.caps[0].max_level == 2


def test_a_problem_loads_without_its_rubric(tmp_path: Path) -> None:
    (tmp_path / "problem.toml").write_text((SAMPLE / "problem.toml").read_text())
    assert load_problem(tmp_path / "problem.toml").title == "Sample coding problem"


@pytest.mark.parametrize(
    ("file", "old", "new", "field"),
    [
        ("rubric.toml", 'version = "1"\n\n[[dimensions]]', "[[dimensions]]", "version"),
        (
            "problem.toml",
            'source = "Written for this repository as a format sample"\n',
            "",
            "source",
        ),
        ("problem.toml", 'licence = "MIT"\n', "", "licence"),
        ("problem.toml", 'licence = "MIT"', 'licence = ""', "licence"),
        ("problem.toml", "minutes = 5", "minutes = 0", "stages.0.minutes"),
        ("problem.toml", "level = 2", "level = 4", "hints.1.level"),
        ("problem.toml", 'id = "code"', 'id = "clarify"', "stages"),
        ("problem.toml", "level = 2", "level = 1", "hints"),
        ("problem.toml", 'interview_type = "coding"', 'interview_type = "quiz"', "interview_type"),
    ],
)
def test_a_wrong_file_fails_and_the_error_names_the_field(
    tmp_path: Path, file: str, old: str, new: str, field: str
) -> None:
    text = broken(file, old, new)
    root = copy_sample(
        tmp_path,
        problem=text if file == "problem.toml" else None,
        rubric=text if file == "rubric.toml" else None,
    )
    with pytest.raises(ContentError) as info:
        load_pair(root)
    assert field in str(info.value)
    assert file in str(info.value)


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        ('id = "co_handles_empty"', 'id = "ps_clarifies_inputs"', "signals"),
        (
            'dimension = "correctness"\nquestion',
            'dimension = "style"\nquestion',
            "signals.2.dimension",
        ),
        (
            'weight = "core"\n\n[[signals]]\nid = "ps_names',
            'weight = "optional"\n\n[[signals]]\nid = "ps_names',
            "weight",
        ),
        (
            'dimension = "problem_solving"\nmax_level',
            'dimension = "style"\nmax_level',
            "caps.0.dimension",
        ),
        ("max_level = 2", "max_level = 5", "caps.0.max_level"),
    ],
)
def test_a_wrong_rubric_names_the_field(tmp_path: Path, old: str, new: str, field: str) -> None:
    root = copy_sample(tmp_path, rubric=broken("rubric.toml", old, new))
    with pytest.raises(ContentError) as info:
        load_rubric(root / "rubric.toml")
    assert field in str(info.value)


def test_a_dimension_without_a_core_signal_is_rejected(tmp_path: Path) -> None:
    text = broken("rubric.toml", 'id = "co_handles_empty"', 'id = "co_handles_empty_a"')
    text = text.replace('weight = "core"\n\n[[caps]]', 'weight = "strong"\n\n[[caps]]')
    root = copy_sample(tmp_path, rubric=text)
    with pytest.raises(ContentError) as info:
        load_rubric(root / "rubric.toml")
    assert "correctness" in str(info.value)
    assert "core" in str(info.value)


def test_a_pair_that_does_not_match_is_rejected(tmp_path: Path) -> None:
    root = copy_sample(
        tmp_path,
        rubric=broken("rubric.toml", 'problem_id = "sample-coding"', 'problem_id = "other"'),
    )
    with pytest.raises(ContentError) as info:
        load_pair(root)
    assert "problem_id" in str(info.value)


def test_a_missing_file_and_bad_toml_are_content_errors(tmp_path: Path) -> None:
    with pytest.raises(ContentError, match="problem.toml"):
        load_problem(tmp_path / "problem.toml")
    (tmp_path / "problem.toml").write_text("id = ")
    with pytest.raises(ContentError, match="problem.toml"):
        load_problem(tmp_path / "problem.toml")


def test_reference_ranges_must_not_be_backwards(tmp_path: Path) -> None:
    text = (SAMPLE / "problem.toml").read_text() + (
        '\n[[reference_ranges]]\nlabel = "rps"\nlow = 500\nhigh = 100\nunit = "1/s"\n'
    )
    (tmp_path / "problem.toml").write_text(text)
    with pytest.raises(ContentError, match="reference_ranges"):
        load_problem(tmp_path / "problem.toml")


def test_the_command_prints_dimensions_and_signal_counts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from interviewloop.content_format.__main__ import main

    assert main([str(SAMPLE)]) == 0
    out = capsys.readouterr().out
    assert "sample-coding" in out
    assert "problem_solving: 1 core, 1 strong" in out
    assert "correctness: 1 core, 0 strong" in out


def test_the_command_reports_a_bad_pair_without_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from interviewloop.content_format.__main__ import main

    assert main([str(tmp_path)]) == 1
    assert "problem.toml" in capsys.readouterr().err


def test_a_cap_can_use_the_hidden_pass_rate(tmp_path: Path) -> None:
    text = broken(
        "rubric.toml",
        "hint_level_at_least = 3",
        "hidden_pass_rate_below = 0.5",
    )
    root = copy_sample(tmp_path, rubric=text)
    cap = load_rubric(root / "rubric.toml").caps[0]
    assert cap.hidden_pass_rate_below == 0.5
    assert cap.hint_level_at_least is None


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("hint_level_at_least = 3", ""),
        ("hint_level_at_least = 3", "hint_level_at_least = 3\nhidden_pass_rate_below = 0.5"),
        ("hint_level_at_least = 3", "hidden_pass_rate_below = 1.5"),
        ("hint_level_at_least = 3", "hidden_pass_rate_below = 0"),
    ],
)
def test_a_cap_needs_exactly_one_valid_condition(tmp_path: Path, old: str, new: str) -> None:
    root = copy_sample(tmp_path, rubric=broken("rubric.toml", old, new))
    with pytest.raises(ContentError) as info:
        load_rubric(root / "rubric.toml")
    assert "caps" in str(info.value)


def test_a_signal_stage_must_be_a_stage_of_the_problem(tmp_path: Path) -> None:
    text = (SAMPLE / "rubric.toml").read_text()
    root = copy_sample(
        tmp_path,
        rubric=text.replace(
            'id = "ps_names_edge_cases"', 'id = "ps_names_edge_cases"\nstage = "nowhere"', 1
        ),
    )
    with pytest.raises(ContentError, match="stage 'nowhere' is not a stage"):
        load_pair(root)


def test_hidden_tests_stage_must_be_a_stage_id(tmp_path: Path) -> None:
    text = (SAMPLE / "problem.toml").read_text()
    first = text.index("[[stages]]")
    path = copy_sample(
        tmp_path, problem=text[:first] + 'hidden_tests_stage = "nowhere"\n' + text[first:]
    )
    with pytest.raises(ContentError, match="hidden_tests_stage"):
        load_problem(path / "problem.toml")


def test_hidden_tests_stage_is_optional_and_accepts_a_stage(tmp_path: Path) -> None:
    assert load_problem(copy_sample(tmp_path) / "problem.toml").hidden_tests_stage is None
    text = (SAMPLE / "problem.toml").read_text()
    stage = load_problem(SAMPLE / "problem.toml").stages[0].id
    first = text.index("[[stages]]")
    path = copy_sample(
        tmp_path, problem=text[:first] + f'hidden_tests_stage = "{stage}"\n' + text[first:]
    )
    assert load_problem(path / "problem.toml").hidden_tests_stage == stage


def candidate_folder(tmp_path: Path, starter: bytes | None, tests: bytes | None) -> Path:
    if starter is not None:
        (tmp_path / "starter.py").write_bytes(starter)
    if tests is not None:
        (tmp_path / "tests_visible.py").write_bytes(tests)
    return tmp_path


def test_a_coding_problem_gives_both_files_as_text_with_newline_line_ends(tmp_path: Path) -> None:
    from interviewloop.content_format import CandidateFiles, load_candidate_files

    folder = candidate_folder(tmp_path, b"def f(): ...\r\n", b"def test_f(): ...\n")
    assert load_candidate_files(folder, "coding") == CandidateFiles(
        "def f(): ...\n", "def test_f(): ...\n"
    )


def test_a_design_problem_gives_none(tmp_path: Path) -> None:
    from interviewloop.content_format import CandidateFiles, load_candidate_files

    assert load_candidate_files(tmp_path, "design") == CandidateFiles(None, None)


@pytest.mark.parametrize(
    ("starter", "tests", "interview_type", "message"),
    [
        (None, b"x", "coding", "starter.py: a coding problem needs"),
        (b"x", None, "coding", "tests_visible.py: a coding problem needs"),
        (b"x", b"x", "design", "a design problem must not have"),
        (None, b"x", "design", "a design problem must not have"),
        (b"x" * 100_001, b"x", "coding", "starter.py: 100001 characters"),
        (b"x", b"x" * 200_001, "coding", "tests_visible.py: 200001 characters"),
        (b"\xff\xfe", b"x", "coding", "starter.py: not valid UTF-8"),
        (b"x", b"\xff", "coding", "tests_visible.py: not valid UTF-8"),
    ],
)
def test_a_folder_that_breaks_a_rule_fails_loudly(
    tmp_path: Path,
    starter: bytes | None,
    tests: bytes | None,
    interview_type: InterviewType,
    message: str,
) -> None:
    from interviewloop.content_format import load_candidate_files

    with pytest.raises(ContentError, match=message):
        load_candidate_files(candidate_folder(tmp_path, starter, tests), interview_type)


def test_the_limits_themselves_are_allowed(tmp_path: Path) -> None:
    from interviewloop.content_format import load_candidate_files

    folder = candidate_folder(tmp_path, b"x" * 100_000, b"x" * 200_000)
    assert load_candidate_files(folder, "coding").starter_code == "x" * 100_000


def test_every_problem_in_the_repository_has_the_files_its_type_needs() -> None:
    from interviewloop.content_format import load_candidate_files, load_pair, round_type

    for folder in sorted((Path(__file__).parents[2] / "content" / "problems").iterdir()):
        problem, _ = load_pair(folder)
        files = load_candidate_files(folder, problem.interview_type)
        assert (files.starter_code is None) == (not round_type(problem.interview_type).code_files)


def test_a_coding_problem_also_gives_its_hidden_tests_when_it_has_them(tmp_path: Path) -> None:
    from interviewloop.content_format import load_candidate_files

    folder = candidate_folder(tmp_path, b"def f(): ...\n", b"def test_f(): ...\n")
    assert load_candidate_files(folder, "coding").hidden_tests is None
    (folder / "tests_hidden.py").write_bytes(b"def test_g(): ...\r\n")
    assert load_candidate_files(folder, "coding").hidden_tests == "def test_g(): ...\n"


def test_a_problem_with_a_hidden_tests_stage_needs_its_hidden_tests(tmp_path: Path) -> None:
    from interviewloop.content_format import load_candidate_files

    folder = candidate_folder(tmp_path, b"x", b"x")
    with pytest.raises(ContentError, match="tests_hidden.py: a problem with hidden_tests_stage"):
        load_candidate_files(folder, "coding", needs_hidden_tests=True)


def test_hidden_tests_have_a_size_limit(tmp_path: Path) -> None:
    from interviewloop.content_format import load_candidate_files

    folder = candidate_folder(tmp_path, b"x", b"x")
    (folder / "tests_hidden.py").write_bytes(b"x" * 200_001)
    with pytest.raises(ContentError, match="tests_hidden.py: 200001 characters"):
        load_candidate_files(folder, "coding")


def test_token_budget_opens_its_hidden_tests_after_the_test_stage() -> None:
    from interviewloop.content_format import load_candidate_files, load_pair

    folder = Path(__file__).parents[2] / "content" / "problems" / "token-budget"
    problem, _ = load_pair(folder)
    assert problem.hidden_tests_stage == "test"
    assert load_candidate_files(folder, "coding", needs_hidden_tests=True).hidden_tests


def test_a_problem_with_no_terms_for_speech_has_none() -> None:
    assert load_problem(SAMPLE / "problem.toml").vocabulary == ()


def test_terms_for_speech_load_and_blank_terms_are_refused(tmp_path: Path) -> None:
    text = (SAMPLE / "problem.toml").read_text()
    head, sep, rest = text.partition("\n[[")
    good = copy_sample(tmp_path, head + '\nvocabulary = ["BM25", "reranker"]\n' + sep + rest)
    assert load_problem(good / "problem.toml").vocabulary == ("BM25", "reranker")
    bad = copy_sample(tmp_path, head + '\nvocabulary = [" "]\n' + sep + rest)
    with pytest.raises(ContentError):
        load_problem(bad / "problem.toml")


def test_every_shipped_problem_lists_terms_for_speech() -> None:
    root = Path(__file__).parents[2] / "content" / "problems"
    for folder in sorted(p for p in root.iterdir() if (p / "problem.toml").exists()):
        terms = load_problem(folder / "problem.toml").vocabulary
        assert 3 <= len(terms) <= 30, folder.name
