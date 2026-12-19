"""Load problem.toml and rubric.toml, and report errors by field."""

import logging
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from interviewloop.content_format.models import Problem, Rubric

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

PROBLEM_FILE = "problem.toml"
RUBRIC_FILE = "rubric.toml"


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


def load_pair(directory: Path) -> tuple[Problem, Rubric]:
    problem = load_problem(directory / PROBLEM_FILE)
    rubric = load_rubric(directory / RUBRIC_FILE)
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
    logger.info("loaded content problem=%s rubric_version=%s", problem.id, rubric.version)
    return problem, rubric


MAX_STARTER_CHARS = 100_000  # the candidate's first snapshot must fit the code limit of the API
MAX_VISIBLE_TESTS_CHARS = 200_000


@dataclass(frozen=True)
class CandidateFiles:
    """The two files a candidate may see. A design problem has neither, so both are None."""

    starter_code: str | None
    visible_tests: str | None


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


def load_candidate_files(directory: Path, interview_type: str) -> CandidateFiles:
    """Read `starter.py` and `tests_visible.py` as text, with `\\n` line ends. They are never
    imported or run here. A coding problem must have both and a design problem neither."""
    files = CandidateFiles(
        starter_code=_candidate_text(directory, "starter.py", MAX_STARTER_CHARS),
        visible_tests=_candidate_text(directory, "tests_visible.py", MAX_VISIBLE_TESTS_CHARS),
    )
    if interview_type == "coding":
        for name, text in (
            ("starter.py", files.starter_code),
            ("tests_visible.py", files.visible_tests),
        ):
            if text is None:
                raise ContentError(
                    f"{name}: a coding problem needs this file, not found in {directory}"
                )
    elif files.starter_code is not None or files.visible_tests is not None:
        raise ContentError(
            f"{directory.name}: a design problem must not have starter.py or tests_visible.py"
        )
    return files
