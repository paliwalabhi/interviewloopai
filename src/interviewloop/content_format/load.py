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


@dataclass(frozen=True)
class ProblemFiles:
    """The two files a candidate may see. A design problem has neither, so both are empty."""

    starter_code: str = ""
    tests_visible: str = ""


def load_problem_files(directory: Path) -> ProblemFiles:
    """Read `starter.py` and `tests_visible.py` as text. They are never imported or run here."""

    def text(name: str) -> str:
        path = directory / name
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    return ProblemFiles(starter_code=text("starter.py"), tests_visible=text("tests_visible.py"))
