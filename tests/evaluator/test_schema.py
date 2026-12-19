from fake_model import load_fixture

from interviewloop.evaluator.findings import RunFindings
from interviewloop.evaluator.schema import findings_model, to_findings, to_wire

FIX = load_fixture()


def test_the_reply_schema_has_one_required_property_per_signal() -> None:
    schema = findings_model(FIX.rubric).model_json_schema()
    signals = schema["$defs"]["Signals"]
    assert set(signals["required"]) == {s.id for s in FIX.rubric.signals}
    assert signals["additionalProperties"] is False


def test_a_reply_converts_back_to_the_findings_type() -> None:
    reply = findings_model(FIX.rubric).model_validate(to_wire(FIX.findings))
    assert to_findings(reply) == FIX.findings
    assert isinstance(to_findings(reply), RunFindings)


def test_present_without_evidence_is_rejected() -> None:
    import pytest

    from interviewloop.models.base import InvalidModelOutput

    wire = to_wire(FIX.findings)
    wire["signals"]["a_ask"] = {"answer": "present", "evidence": [], "reason": ""}
    reply = findings_model(FIX.rubric).model_validate(wire)
    with pytest.raises(InvalidModelOutput, match="did not fit"):
        to_findings(reply)


def test_evidence_comes_before_the_answer_in_each_signal() -> None:
    wire = findings_model(FIX.rubric).model_json_schema()["$defs"]["WireFinding"]
    assert list(wire["properties"]) == ["evidence", "reason", "answer"]
