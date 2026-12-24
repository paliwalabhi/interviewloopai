"""The arguments of ``interviewloop review``, as one type for each mode (``docs/cli.md``)."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

# The parser's defaults. A flag left at its default counts as not given.
LEVEL: Literal["senior"] = "senior"
RUNS_DIR = Path("check-runs")
LIMITS = Path("check_limits.toml")


class UsageError(ValueError):
    """The arguments do not make one mode."""


@dataclass(frozen=True)
class Spend:
    yes_spend: bool
    runs_dir: Path
    limits: Path


@dataclass(frozen=True)
class OneFolder:
    path: Path


@dataclass(frozen=True)
class PlantedFaults:
    path: Path
    problems_dir: Path


@dataclass(frozen=True)
class Rules:
    folder: Path


@dataclass(frozen=True)
class Critic:
    source: OneFolder | PlantedFaults
    critic: str
    spend: Spend


@dataclass(frozen=True)
class Revise:
    source: OneFolder | PlantedFaults
    writer: str
    critic: str
    spend: Spend


@dataclass(frozen=True)
class Generate:
    folder: Path
    level: Literal["mid", "senior"]
    writer: str
    verifier: str
    third: str
    spend: Spend


@dataclass(frozen=True)
class Label:
    fixtures: Path
    verifier: str
    problems_dir: Path
    spend: Spend


Mode = Rules | Critic | Revise | Generate | Label

# The flags each mode takes. A problem folder is positional, so it is not listed.
_CRITIC_TAKES = {"--problems-dir", "--yes-spend", "--runs-dir", "--limits"}
_TAKES = {
    "a problem folder alone": set[str](),
    "--critic": {"--critic", "--faults"} | _CRITIC_TAKES,
    "--revise": {"--revise", "--faults", "--writer", "--critic"} | _CRITIC_TAKES,
    "--generate": {
        "--generate",
        "--level",
        "--writer",
        "--verifier",
        "--third",
        "--yes-spend",
        "--runs-dir",
        "--limits",
    },
    "--label": {"--label", "--verifier"} | _CRITIC_TAKES,
}


def _given(args: argparse.Namespace, problems_dir: Path) -> list[str]:
    """The flags given, in the parser's order. A new flag is refused until a mode takes it."""
    defaults = {
        "yes_spend": False,
        "revise": False,
        "generate": False,
        "level": LEVEL,
        "problems_dir": problems_dir,
        "runs_dir": RUNS_DIR,
        "limits": LIMITS,
    }
    return [
        "--" + name.replace("_", "-")
        for name, value in vars(args).items()
        if name not in ("command", "problem_folder") and value != defaults.get(name)
    ]


def _refuse_ignored(args: argparse.Namespace, problems_dir: Path, mode: str) -> None:
    ignored = [flag for flag in _given(args, problems_dir) if flag not in _TAKES[mode]]
    if ignored:
        raise UsageError(f"{mode} does not take {', '.join(ignored)}")


def parse_review(args: argparse.Namespace, problems_dir: Path) -> Mode:
    """``problems_dir`` is the parser's default for ``--problems-dir``."""
    folder: Path | None = args.problem_folder
    if sum(x is not None for x in (folder, args.faults, args.label)) != 1:
        raise UsageError("give one of a problem folder, --faults or --label")

    # The first of these that is given picks the mode.
    if args.revise:
        mode = "--revise"
    elif args.label is not None:
        mode = "--label"
    elif args.generate:
        mode = "--generate"
    elif args.critic is not None:
        mode = "--critic"
    elif folder is None:
        raise UsageError("--faults needs --critic")
    else:
        _refuse_ignored(args, problems_dir, "a problem folder alone")
        return Rules(folder)
    _refuse_ignored(args, problems_dir, mode)

    spend = Spend(args.yes_spend, args.runs_dir, args.limits)
    source = (
        OneFolder(folder) if folder is not None else PlantedFaults(args.faults, args.problems_dir)
    )
    if mode == "--revise":
        if args.writer is None or args.critic is None:
            raise UsageError("--revise needs --writer and --critic")
        return Revise(source, args.writer, args.critic, spend)
    if mode == "--label":
        if args.verifier is None:
            raise UsageError("--label needs --verifier")
        return Label(args.label, args.verifier, args.problems_dir, spend)
    if mode == "--generate":
        if folder is None or None in (args.writer, args.verifier, args.third):
            raise UsageError("--generate needs a problem folder, --writer, --verifier and --third")
        return Generate(folder, args.level, args.writer, args.verifier, args.third, spend)
    return Critic(source, args.critic, spend)
