"""Signals that code answers from the session log. The model is never asked about them."""

from interviewloop.content_format import Rubric
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import Absent, Evidence, Finding, Present, RunFindings


def computed_findings(rubric: Rubric, facts: Facts) -> dict[str, Finding]:
    found: dict[str, Finding] = {}
    for signal in rubric.signals:
        if signal.computed == "visible_tests_run":
            if facts.first_visible_run_seq is None:
                found[signal.id] = Absent(
                    answer="absent", reason="No run of the visible tests was recorded."
                )
            else:
                runs = facts.visible_test_runs
                found[signal.id] = Present(
                    answer="present",
                    evidence=(
                        Evidence(
                            seq=facts.first_visible_run_seq,
                            quote=f"The visible tests were run {runs} time(s).",
                        ),
                    ),
                    computed=True,
                )
    return found


def merge_computed(findings: RunFindings, rubric: Rubric, facts: Facts) -> RunFindings:
    """The model's findings with every computed signal set by code."""
    computed = computed_findings(rubric, facts)
    if not computed:
        return findings
    return findings.model_copy(update={"signals": {**findings.signals, **computed}})
