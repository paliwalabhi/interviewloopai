"""Finds rubric text and reference-range text, for the leak guard, the content review and the
content tests."""

import re

from interviewloop.content_format.models import Problem, Rubric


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
