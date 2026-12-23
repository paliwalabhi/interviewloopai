"""Load problem.toml and rubric.toml, and report errors by field."""

import logging
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from interviewloop.content_format.models import InterviewType, JobLevel, Problem, Role, Rubric
from interviewloop.content_format.round_types import round_type

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

PROBLEM_FILE = "problem.toml"
RUBRIC_FILE = "rubric.toml"
ROLE_FILE = "role.toml"


class ContentError(ValueError):
    """A content file is missing, is not valid TOML, or has a wrong field."""


def _read(path: Path, model: type[T]) -> T:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ContentError(f"{path.name}: file not found at {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ContentError(f"{path.name}: not valid TOML: {exc}") from exc
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        lines = []
        for err in exc.errors(include_url=False, include_input=False):
            where = ".".join(str(part) for part in err["loc"])
            msg = err["msg"].removeprefix("Value error, ")
            lines.append(f"{path.name}: {where}: {msg}" if where else f"{path.name}: {msg}")
        raise ContentError("\n".join(lines)) from exc


def load_problem(path: Path) -> Problem:
    return _read(path, Problem)


def load_rubric(path: Path) -> Rubric:
    return _read(path, Rubric)


def load_rubrics(directory: Path) -> dict[JobLevel, Rubric]:
    """The folder's rubrics by job level: `rubric-<level>.toml`, and `rubric.toml` as the senior
    one. A file's `job_level` must match its name."""
    found: dict[JobLevel, Rubric] = {}
    plain = directory / RUBRIC_FILE
    if plain.is_file():
        rubric = load_rubric(plain)
        if rubric.job_level != "senior":
            raise ContentError(f"{RUBRIC_FILE}: job_level '{rubric.job_level}', must be senior")
        found["senior"] = rubric
    levels: tuple[JobLevel, ...] = ("mid", "senior")
    for level in levels:
        path = directory / f"rubric-{level}.toml"
        if not path.is_file():
            continue
        rubric = load_rubric(path)
        if rubric.job_level != level:
            raise ContentError(f"{path.name}: job_level '{rubric.job_level}', must be {level}")
        if level in found:
            raise ContentError(
                f"{directory.name}: two senior rubrics, {RUBRIC_FILE} and {path.name}"
            )
        found[level] = rubric
    if not found:
        raise ContentError(f"{RUBRIC_FILE}: no rubric in {directory}")
    return found


def load_pair(directory: Path) -> tuple[Problem, Rubric]:
    """The problem and its senior rubric, after checking every rubric in the folder."""
    problem, rubrics = load_problem_rubrics(directory)
    if "senior" not in rubrics:
        raise ContentError(f"{directory.name}: no senior rubric")
    return problem, rubrics["senior"]


def load_problem_rubrics(directory: Path) -> tuple[Problem, dict[JobLevel, Rubric]]:
    problem = load_problem(directory / PROBLEM_FILE)
    rubrics = load_rubrics(directory)
    for level, rubric in rubrics.items():
        _check_pair(problem, rubric)
        logger.info(
            "loaded content problem=%s job_level=%s rubric_version=%s",
            problem.id,
            level,
            rubric.version,
        )
    return problem, rubrics


# Version 1 scores what a candidate said and did, never how they sound (AGENTS.md).
_HOW_THEY_SOUND = re.compile(
    r"\b(tone|confiden\w*|enthusias\w*|emotion\w*|accent|charisma\w*)\b",
    re.IGNORECASE,
)


def _check_pair(problem: Problem, rubric: Rubric) -> None:
    for signal in rubric.signals:
        if _HOW_THEY_SOUND.search(signal.question):
            raise ContentError(
                f"{RUBRIC_FILE}: signal '{signal.id}': asks how the candidate sounds, which is "
                "never scored"
            )
    needed = [p for p in round_type(problem.interview_type).packages if p not in problem.packages]
    if needed:
        names = ", ".join(f'"{p}"' for p in needed)
        raise ContentError(
            f"{PROBLEM_FILE}: an {problem.interview_type} problem needs packages = [{names}]"
        )
    if problem.reference_ranges and not round_type(problem.interview_type).checks_numbers:
        raise ContentError(
            f"{PROBLEM_FILE}: reference_ranges: {problem.interview_type} problems do not check "
            "stated numbers"
        )
    if rubric.problem_id != problem.id:
        raise ContentError(
            f"{RUBRIC_FILE}: problem_id '{rubric.problem_id}' does not match "
            f"problem id '{problem.id}'"
        )
    if rubric.interview_type != problem.interview_type:
        raise ContentError(
            f"{RUBRIC_FILE}: interview_type '{rubric.interview_type}' does not match "
            f"the problem's '{problem.interview_type}'"
        )
    stage_ids = {s.id for s in problem.stages}
    for signal in rubric.signals:
        if signal.stage is not None and signal.stage not in stage_ids:
            raise ContentError(
                f"{RUBRIC_FILE}: signal '{signal.id}': stage '{signal.stage}' is not a stage "
                f"of problem '{problem.id}'"
            )


def load_role(path: Path) -> Role:
    return _read(path, Role)


def roles_dir_for(problems_dir: Path) -> Path:
    """Roles live in `roles/` beside the problems folder, as in `content/roles`."""
    return problems_dir.parent / "roles"


def load_roles(directory: Path, problems: Mapping[str, Problem]) -> dict[str, Role]:
    """Load every `<id>/role.toml` in the folder, by id. Each round must name a loaded problem,
    and each loaded problem must be in exactly one role."""
    folders = (
        sorted(p for p in directory.iterdir() if (p / ROLE_FILE).is_file())
        if directory.is_dir()
        else []
    )
    if not folders:
        raise ContentError(f"{ROLE_FILE}: no roles found in {directory}")
    roles: dict[str, Role] = {}
    owner: dict[str, str] = {}
    for folder in folders:
        role = load_role(folder / ROLE_FILE)
        if role.id != folder.name:
            raise ContentError(
                f"{ROLE_FILE}: folder '{folder.name}' does not match the role id '{role.id}'"
            )
        for round_ in role.rounds:
            if round_.problem not in problems:
                raise ContentError(
                    f"{folder.name}/{ROLE_FILE}: round '{round_.name}': '{round_.problem}' is "
                    "not a problem"
                )
            if round_.problem in owner:
                raise ContentError(
                    f"{ROLE_FILE}: problem '{round_.problem}' is in more than one role: "
                    f"'{owner[round_.problem]}' and '{role.id}'"
                )
            owner[round_.problem] = role.id
        roles[role.id] = role
    for pid in problems:
        if pid not in owner:
            raise ContentError(f"{ROLE_FILE}: problem '{pid}' is in no role")
    logger.info("loaded roles count=%s", len(roles))
    return roles


def find_role(directory: Path, problem_id: str) -> Role:
    """The role whose rounds name this problem, for a command that loads one problem. The full
    checks of `load_roles` need every problem, so they run when the server starts."""
    paths = sorted(directory.glob(f"*/{ROLE_FILE}")) if directory.is_dir() else []
    roles = [load_role(path) for path in paths]
    found = [role for role in roles if any(r.problem == problem_id for r in role.rounds)]
    if len(found) != 1:
        where = "no role" if not found else "more than one role"
        raise ContentError(f"{ROLE_FILE}: problem '{problem_id}' is in {where} in {directory}")
    return found[0]


def roles_by_problem(roles: Mapping[str, Role]) -> dict[str, Role]:
    return {r.problem: role for role in roles.values() for r in role.rounds}


MAX_STARTER_CHARS = 100_000  # the candidate's first snapshot must fit the code limit of the API
MAX_VISIBLE_TESTS_CHARS = 200_000
MAX_HIDDEN_TESTS_CHARS = 200_000


@dataclass(frozen=True)
class CandidateFiles:
    """The files a candidate may see. A design problem has none, so all are None. The hidden
    tests are shown only once the session has released them."""

    starter_code: str | None
    visible_tests: str | None
    hidden_tests: str | None = None
    # data.sql of an SQL problem: the tables and rows its query runs on, shown to the candidate.
    data_sql: str | None = None


def _candidate_text(directory: Path, name: str, limit: int) -> str | None:
    path = directory / name
    if not path.is_file():
        return None
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ContentError(f"{name}: not valid UTF-8 at {path}") from exc
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > limit:
        raise ContentError(f"{name}: {len(text)} characters, the limit is {limit}")
    return text


def load_candidate_files(
    directory: Path, interview_type: InterviewType, *, needs_hidden_tests: bool = False
) -> CandidateFiles:
    """Read the starter file, `tests_visible.py`, `tests_hidden.py` and, for SQL, `data.sql`
    as text, with `\\n` line ends. They are never imported or run here. A round type with code
    files (`round_types.py`) must have its starter file and `tests_visible.py`, and no other
    round's files. A problem with a `hidden_tests_stage` passes `needs_hidden_tests`."""
    kind = round_type(interview_type)
    every_file = ("starter.py", "starter.sql", "data.sql", "tests_visible.py", "tests_hidden.py")
    allowed = (
        {kind.starter_file, kind.data_file, "tests_visible.py", "tests_hidden.py"}
        if kind.code_files
        else set()
    )
    present = [name for name in every_file if (directory / name).is_file()]
    stray = [name for name in present if name not in allowed]
    if stray:
        raise ContentError(
            f"{directory.name}: a {interview_type} problem must not have {', '.join(stray)}"
        )
    starter = kind.starter_file
    files = CandidateFiles(
        starter_code=_candidate_text(directory, starter, MAX_STARTER_CHARS) if starter else None,
        visible_tests=_candidate_text(directory, "tests_visible.py", MAX_VISIBLE_TESTS_CHARS),
        hidden_tests=_candidate_text(directory, "tests_hidden.py", MAX_HIDDEN_TESTS_CHARS),
        data_sql=(
            _candidate_text(directory, kind.data_file, MAX_VISIBLE_TESTS_CHARS)
            if kind.data_file
            else None
        ),
    )
    if needs_hidden_tests and files.hidden_tests is None:
        raise ContentError(
            f"tests_hidden.py: a problem with hidden_tests_stage needs this file, "
            f"not found in {directory}"
        )
    if kind.code_files:
        required = [
            (starter, files.starter_code),
            ("tests_visible.py", files.visible_tests),
            (kind.data_file, files.data_sql),
        ]
        for name, text in required:
            if name is not None and text is None:
                raise ContentError(
                    f"{name}: a {interview_type} problem needs this file, not found in {directory}"
                )
    return files
