"""A problem holds one rubric per job level, and a role says which levels it offers."""

import shutil
from pathlib import Path

import pytest

from interviewloop.content_format import ContentError, load_role, load_rubrics

ROOT = Path(__file__).parents[2]
TOKEN = ROOT / "content" / "problems" / "token-budget"


def folder_with(tmp_path: Path, **files: str) -> Path:
    shutil.copy(TOKEN / "problem.toml", tmp_path / "problem.toml")
    rubric = (TOKEN / "rubric.toml").read_text()
    for name, level in files.items():
        text = (
            rubric
            if level == ""
            else rubric.replace(
                'interview_type = "coding"', f'interview_type = "coding"\njob_level = "{level}"', 1
            )
        )
        (tmp_path / f"{name.replace('_', '-')}.toml").write_text(text)
    return tmp_path


def test_a_plain_rubric_toml_is_the_senior_rubric() -> None:
    rubrics = load_rubrics(TOKEN)
    assert list(rubrics) == ["senior"]
    assert rubrics["senior"].job_level == "senior"


def test_a_rubric_per_level_loads_both(tmp_path: Path) -> None:
    rubrics = load_rubrics(folder_with(tmp_path, rubric_mid="mid", rubric_senior="senior"))
    assert sorted(rubrics) == ["mid", "senior"]
    assert rubrics["mid"].job_level == "mid"


def test_a_rubric_file_whose_level_differs_from_its_name_fails(tmp_path: Path) -> None:
    with pytest.raises(ContentError, match=r"rubric-mid\.toml: job_level 'senior'"):
        load_rubrics(folder_with(tmp_path, rubric_mid="senior"))


def test_a_plain_rubric_and_a_senior_rubric_together_fail(tmp_path: Path) -> None:
    with pytest.raises(ContentError, match="two senior rubrics"):
        load_rubrics(folder_with(tmp_path, rubric="", rubric_senior="senior"))


def test_a_folder_with_no_rubric_fails(tmp_path: Path) -> None:
    shutil.copy(TOKEN / "problem.toml", tmp_path / "problem.toml")
    with pytest.raises(ContentError, match="no rubric"):
        load_rubrics(tmp_path)


ROLE = """
id = "r"
title = "R"
version = "1"
interviewer = "an engineer"
position = "a role"
{levels}
[[rounds]]
name = "Coding"
problem = "token-budget"
"""


def role(tmp_path: Path, levels: str) -> Path:
    (tmp_path / "role.toml").write_text(ROLE.format(levels=levels))
    return tmp_path / "role.toml"


def test_a_role_offers_senior_unless_it_says_otherwise(tmp_path: Path) -> None:
    assert load_role(role(tmp_path, "")).levels == ("senior",)


def test_a_role_can_offer_mid_level_and_senior(tmp_path: Path) -> None:
    assert load_role(role(tmp_path, 'levels = ["mid", "senior"]')).levels == ("mid", "senior")


@pytest.mark.parametrize("levels", ["levels = []", 'levels = ["senior", "senior"]'])
def test_a_role_with_no_level_or_a_repeated_level_fails(tmp_path: Path, levels: str) -> None:
    with pytest.raises(ContentError, match="levels"):
        load_role(role(tmp_path, levels))
