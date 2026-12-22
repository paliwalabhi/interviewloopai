"""What the candidate and the interviewer may see of a problem.

Neither view shows a signal, a cap, a reference range or any rubric text. The rule is code, so a
new field on ``Problem`` is hidden until someone adds it here.

``python -m interviewloop.content_format.views <problem-folder>`` prints both views and checks
them for rubric text. It exits 1 if anything leaks.
"""

import re
import sys
from pathlib import Path

from interviewloop.content_format.load import ContentError, load_pair
from interviewloop.content_format.models import Problem, Rubric


def candidate_view(problem: Problem) -> str:
    """Title, statement and the names of the stages."""
    stages = "\n".join(f"{n}. {s.name}" for n, s in enumerate(problem.stages, start=1))
    return f"{problem.title}\n\n{problem.statement.strip()}\n\nStages:\n{stages}\n"


def interviewer_view(problem: Problem) -> str:
    """The candidate view, plus what each stage is for and the hint ladder."""
    stages = "\n".join(
        f"{n}. {s.name} ({s.minutes} min): {s.goal}" for n, s in enumerate(problem.stages, start=1)
    )
    facts = "".join(f"\n- {f}" for f in problem.facts)
    facts = f"\n\nFacts, given when asked:{facts}" if facts else ""
    text = f"{problem.title}\n\n{problem.statement.strip()}{facts}\n\nStages:\n{stages}\n"
    if problem.hints:
        hints = "\n".join(f"Level {h.level}: {h.text}" for h in problem.hints)
        text += f"\nHints, to give one level at a time and only when asked or stuck:\n{hints}\n"
    return text


def _number_forms(value: float) -> list[str]:
    forms = [f"{value:g}"]
    if value == int(value):
        forms.append(f"{int(value):,}")
        if value >= 1e9:
            forms.append(f"{value / 1e9:g} billion")
    return forms


def leaked_strings(text: str, problem: Problem, rubric: Rubric) -> list[str]:
    """Rubric text and reference-range text found in ``text``. An empty list means no leak."""
    lowered = text.lower()
    found: list[str] = []
    secrets = [s.id for s in rubric.signals] + [s.question for s in rubric.signals]
    secrets += [c.id for c in rubric.caps] + [r.label for r in problem.reference_ranges]
    for secret in secrets:
        if secret.lower() in lowered:
            found.append(secret)
    for reference in problem.reference_ranges:
        for value in (reference.low, reference.high):
            for form in _number_forms(value):
                if re.search(rf"(?<![\d.,]){re.escape(form)}(?![\d]|,\d|\.\d)", text):
                    found.append(form)
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.stdout.write("usage: python -m interviewloop.content_format.views <problem-folder>\n")
        return 2
    try:
        problem, rubric = load_pair(Path(argv[0]))
    except ContentError as exc:
        sys.stdout.write(f"{exc}\n")
        return 1
    leaks = 0
    for name, view in (
        ("candidate", candidate_view(problem)),
        ("interviewer", interviewer_view(problem)),
    ):
        sys.stdout.write(f"=== {name} view ===\n{view}\n")
        found = leaked_strings(view, problem, rubric)
        leaks += len(found)
        sys.stdout.write(f"leaks in {name} view: {', '.join(found) if found else 'none'}\n")
    return 1 if leaks else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
