"""Print a problem and rubric pair: ``python -m interviewloop.content_format <folder>``."""

import sys
from pathlib import Path

from interviewloop.content_format.load import ContentError, load_pair


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.stderr.write("usage: python -m interviewloop.content_format <folder>\n")
        return 2
    try:
        problem, rubric = load_pair(Path(argv[0]))
    except ContentError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write(f"{problem.id} ({problem.interview_type}), rubric version {rubric.version}\n")
    for dimension in rubric.dimensions:
        core = sum(1 for s in rubric.signals if s.dimension == dimension.id and s.weight == "core")
        strong = sum(
            1 for s in rubric.signals if s.dimension == dimension.id and s.weight == "strong"
        )
        sys.stdout.write(f"  {dimension.id}: {core} core, {strong} strong\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
