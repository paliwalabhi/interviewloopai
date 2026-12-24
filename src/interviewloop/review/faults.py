"""Faults planted in copies of real content, to measure the critic (``docs/content-review.md``)."""

import shutil
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from interviewloop.content_format import ContentError
from interviewloop.content_format.load import PROBLEM_FILE, RUBRIC_FILE
from interviewloop.review.critic import RuleName, parts
from interviewloop.review.findings import Finding

Kind = Literal[
    "wrong-range",
    "unprovable-signal",
    "mid-stricter",
    "same-thing",
    "contradiction",
    "hint-gives-away",
]

RUBRIC_FILES = (RUBRIC_FILE, "rubric-mid.toml", "rubric-senior.toml")
# Everything a fault or a revision may change.
CONTENT_FILES = (PROBLEM_FILE, *RUBRIC_FILES)

# The rules that name what a fault of each kind is. A finding under any other rule saw something
# else in the right place.
_RULES: dict[Kind, frozenset[RuleName]] = {
    "wrong-range": frozenset({"wrong-range"}),
    "unprovable-signal": frozenset({"quote-provable", "observable", "one-place"}),
    "mid-stricter": frozenset({"level-order"}),
    "same-thing": frozenset({"same-thing"}),
    "contradiction": frozenset({"contradiction"}),
    "hint-gives-away": frozenset({"hint-gives-away"}),
}


class FaultError(ValueError):
    """A fault file is wrong, or a fault does not apply. The message says which and why."""


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Fault(_Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    kind: Kind
    # The folder's name under the problems folder.
    problem: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    file: Literal["problem.toml", "rubric.toml", "rubric-mid.toml", "rubric-senior.toml"]
    # A finding on any of these, in ``file``, under a rule for ``kind``, catches the fault.
    targets: tuple[str, ...] = Field(min_length=1)
    old: str = Field(min_length=1)
    new: str

    def named_by(self, finding: Finding) -> bool:
        return finding.file == self.file and finding.target in self.targets

    def caught_by(self, finding: Finding) -> bool:
        return self.named_by(finding) and finding.rule in _RULES[self.kind]


class _FaultFile(_Strict):
    faults: tuple[Fault, ...] = Field(min_length=1)


def load_faults(path: Path) -> tuple[Fault, ...]:
    if not path.is_file():
        raise FaultError(
            f"no faults file at {path}. The held-out faults are written apart from the tuning "
            "faults (docs/content-review.md)."
        )
    try:
        data = _FaultFile.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except tomllib.TOMLDecodeError as exc:
        raise FaultError(f"{path.name}: not valid TOML: {exc}") from exc
    except ValidationError as exc:
        first = exc.errors(include_url=False, include_input=False)[0]
        where = ".".join(str(part) for part in first["loc"])
        raise FaultError(f"{path.name}: {where}: {first['msg']}") from exc
    ids = [f.id for f in data.faults]
    for fault_id in ids:
        if ids.count(fault_id) > 1:
            raise FaultError(f"{path.name}: duplicate fault id '{fault_id}'")
    return data.faults


def copy_content(source: Path, into: Path) -> None:
    """The problem's TOML files into the new folder ``into``. Nothing else is copied, so no test
    or solution goes with them."""
    into.mkdir(parents=True)
    for name in CONTENT_FILES:
        if (source / name).is_file():
            shutil.copyfile(source / name, into / name)


def apply_fault(fault: Fault, problems_dir: Path, into: Path) -> Path:
    """A changed copy of the problem's TOML files in ``into``. Nothing else is copied."""
    source = problems_dir / fault.problem
    copy_content(source, into)
    target = into / fault.file
    if not target.is_file():
        raise FaultError(f"{fault.id}: {source / fault.file} does not exist")
    text = target.read_text(encoding="utf-8")
    count = text.count(fault.old)
    if count != 1:
        raise FaultError(
            f"{fault.id}: the old text occurs {count} times in {fault.file}, not exactly once"
        )
    if fault.new == fault.old:
        raise FaultError(f"{fault.id}: the new text is the same as the old")
    target.write_text(text.replace(fault.old, fault.new), encoding="utf-8")
    try:
        named = {(p.file, p.target) for p in parts(into)}
    except (ContentError, UnicodeDecodeError) as exc:
        raise FaultError(f"{fault.id}: the changed folder does not load: {exc}") from exc
    for wanted in fault.targets:
        if (fault.file, wanted) not in named:
            raise FaultError(f"{fault.id}: {fault.file} has no target '{wanted}'")
    return into
