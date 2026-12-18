import pytest
from pydantic import TypeAdapter, ValidationError

from interviewloop.content_format import Rubric
from interviewloop.evaluator.findings import (
    Finding,
    RunFindings,
    rubric_mismatches,
)

RUBRIC = Rubric.model_validate(
    {
        "id": "r",
        "problem_id": "p",
        "interview_type": "coding",
        "version": "1",
        "dimensions": [{"id": "d", "name": "D"}],
        "signals": [
            {"id": "s1", "dimension": "d", "question": "Q1?", "weight": "core"},
            {"id": "s2", "dimension": "d", "question": "Q2?", "weight": "strong"},
        ],
    }
)

FINDING: TypeAdapter[Finding] = TypeAdapter(Finding)


def test_present_needs_evidence() -> None:
    with pytest.raises(ValidationError):
        FINDING.validate_python({"answer": "present", "evidence": []})
    with pytest.raises(ValidationError):
        FINDING.validate_python({"answer": "present"})


def test_absent_needs_a_reason() -> None:
    with pytest.raises(ValidationError):
        FINDING.validate_python({"answer": "absent", "reason": ""})


def test_unknown_answer_is_rejected() -> None:
    with pytest.raises(ValidationError):
        FINDING.validate_python({"answer": "maybe"})


def test_findings_round_trip_through_json() -> None:
    findings = RunFindings.model_validate(
        {
            "signals": {
                "s1": {"answer": "present", "evidence": [{"seq": 3, "quote": "I would cache it"}]},
                "s2": {"answer": "not_assessed"},
            },
            "unscored_strengths": [
                {"text": "Clear naming", "evidence": [{"seq": 4, "quote": "def fit_messages"}]}
            ],
        }
    )
    assert RunFindings.model_validate_json(findings.model_dump_json()) == findings


def test_a_matching_rubric_has_no_mismatches() -> None:
    findings = RunFindings.model_validate(
        {"signals": {"s1": {"answer": "not_assessed"}, "s2": {"answer": "not_assessed"}}}
    )
    assert rubric_mismatches(findings, RUBRIC) == []


def test_unknown_and_missing_signals_are_reported() -> None:
    findings = RunFindings.model_validate(
        {"signals": {"s1": {"answer": "not_assessed"}, "s9": {"answer": "not_assessed"}}}
    )
    problems = rubric_mismatches(findings, RUBRIC)
    assert any("s9" in p and "unknown" in p for p in problems)
    assert any("s2" in p and "missing" in p for p in problems)
