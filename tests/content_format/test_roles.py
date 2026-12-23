"""role.toml: a role names its rounds, and every problem belongs to exactly one role."""

from pathlib import Path

import pytest

from interviewloop.content_format import (
    ContentError,
    find_role,
    load_pair,
    load_role,
    load_roles,
    roles_by_problem,
    roles_dir_for,
)

ROOT = Path(__file__).parents[2]
PROBLEMS_DIR = ROOT / "content" / "problems"
PROBLEMS = {p: load_pair(PROBLEMS_DIR / p)[0] for p in ("token-budget", "shared-case")}
ALL = {p.name: load_pair(p)[0] for p in sorted(PROBLEMS_DIR.iterdir())}

ROLE = """
id = "ai-engineering"
title = "Senior Software Engineer (AI engineering)"
version = "1"
interviewer = "a senior engineer"
position = "a senior AI engineering role"

[[rounds]]
name = "Coding"
problem = "token-budget"

[[rounds]]
name = "System design"
problem = "shared-case"
"""


def write_role(root: Path, text: str, folder: str = "ai-engineering") -> Path:
    (root / folder).mkdir(parents=True, exist_ok=True)
    (root / folder / "role.toml").write_text(text)
    return root


def test_the_roles_folder_sits_beside_the_problems_folder() -> None:
    assert roles_dir_for(PROBLEMS_DIR) == ROOT / "content" / "roles"


def test_the_ai_engineering_role_holds_both_problems() -> None:
    roles = load_roles(roles_dir_for(PROBLEMS_DIR), ALL)
    assert "ai-engineering" in roles
    role = roles["ai-engineering"]
    assert role.title == "Senior Software Engineer (AI engineering)"
    assert [(r.name, r.problem) for r in role.rounds] == [
        ("Coding", "token-budget"),
        ("System design", "shared-case"),
    ]
    by_problem = roles_by_problem(roles)
    assert by_problem["token-budget"] is role
    assert by_problem["shared-case"] is role


def test_a_role_file_with_a_wrong_field_names_the_file_and_the_field(tmp_path: Path) -> None:
    write_role(tmp_path, ROLE.replace('version = "1"\n', ""))
    with pytest.raises(ContentError, match=r"role\.toml: version: Field required"):
        load_role(tmp_path / "ai-engineering" / "role.toml")


def test_a_role_with_no_rounds_fails(tmp_path: Path) -> None:
    write_role(tmp_path, ROLE.split("[[rounds]]")[0])
    with pytest.raises(ContentError, match="rounds"):
        load_role(tmp_path / "ai-engineering" / "role.toml")


def test_a_role_that_names_one_problem_twice_fails(tmp_path: Path) -> None:
    write_role(tmp_path, ROLE.replace('problem = "shared-case"', 'problem = "token-budget"'))
    with pytest.raises(ContentError, match="token-budget.*more than once"):
        load_role(tmp_path / "ai-engineering" / "role.toml")


def test_a_round_with_an_unknown_problem_fails(tmp_path: Path) -> None:
    write_role(tmp_path, ROLE.replace('problem = "shared-case"', 'problem = "no-such"'))
    with pytest.raises(ContentError, match="no-such.*not a problem"):
        load_roles(tmp_path, PROBLEMS)


def test_a_problem_in_no_role_fails(tmp_path: Path) -> None:
    write_role(tmp_path, ROLE.split('[[rounds]]\nname = "System design"')[0])
    with pytest.raises(ContentError, match="shared-case.*no role"):
        load_roles(tmp_path, PROBLEMS)


def test_a_problem_in_two_roles_fails(tmp_path: Path) -> None:
    write_role(tmp_path, ROLE)
    write_role(tmp_path, ROLE.replace('id = "ai-engineering"', 'id = "other"'), folder="other")
    with pytest.raises(ContentError, match="in more than one role"):
        load_roles(tmp_path, PROBLEMS)


def test_a_folder_that_does_not_match_its_role_id_fails(tmp_path: Path) -> None:
    write_role(tmp_path, ROLE, folder="misnamed")
    with pytest.raises(ContentError, match="folder 'misnamed'.*'ai-engineering'"):
        load_roles(tmp_path, PROBLEMS)


def test_no_roles_folder_fails(tmp_path: Path) -> None:
    with pytest.raises(ContentError, match="no roles found"):
        load_roles(tmp_path / "missing", PROBLEMS)


def test_find_role_returns_the_one_role_of_a_problem_without_loading_the_others() -> None:
    role = find_role(roles_dir_for(PROBLEMS_DIR), "shared-case")
    assert role.id == "ai-engineering"


def test_find_role_fails_for_a_problem_in_no_role(tmp_path: Path) -> None:
    write_role(tmp_path, ROLE)
    with pytest.raises(ContentError, match="'no-such' is in no role"):
        find_role(tmp_path, "no-such")
