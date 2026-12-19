import pytest
from fake_model import FakeModel, load_fixture

from interviewloop.content_format import Rubric
from interviewloop.evaluator.computed import computed_findings, merge_computed
from interviewloop.evaluator.evaluate import Evaluated, evaluate
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import Absent, Present
from interviewloop.evaluator.prompt import render_rubric
from interviewloop.evaluator.quotes import check_quotes
from interviewloop.evaluator.schema import findings_model, to_wire

pytestmark = pytest.mark.anyio

FIX = load_fixture()
SIGNAL = "t_run"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def computed_rubric() -> Rubric:
    signals = tuple(
        s.model_copy(update={"computed": "visible_tests_run"}) if s.id == SIGNAL else s
        for s in FIX.rubric.signals
    )
    return FIX.rubric.model_copy(update={"signals": signals})


def with_runs(runs: int, first: int | None) -> Facts:
    return FIX.facts.model_copy(update={"visible_test_runs": runs, "first_visible_run_seq": first})


def test_code_answers_present_from_a_visible_run() -> None:
    found = computed_findings(computed_rubric(), with_runs(2, 7))[SIGNAL]
    assert isinstance(found, Present)
    assert found.computed and found.evidence[0].seq == 7


def test_code_answers_absent_when_no_visible_run_was_recorded() -> None:
    found = computed_findings(computed_rubric(), with_runs(0, None))[SIGNAL]
    assert isinstance(found, Absent)


def test_the_model_is_not_asked_about_a_computed_signal() -> None:
    rubric = computed_rubric()
    assert SIGNAL not in render_rubric(rubric)
    assert (
        SIGNAL not in findings_model(rubric).model_json_schema()["$defs"]["Signals"]["properties"]
    )


def test_the_model_cannot_answer_a_computed_signal() -> None:
    rubric = computed_rubric()
    reply = to_wire(FIX.findings)
    with pytest.raises(ValueError, match=SIGNAL):
        findings_model(rubric).model_validate(reply)


def test_a_computed_quote_is_not_checked_against_the_candidate_text() -> None:
    merged = merge_computed(FIX.findings, computed_rubric(), with_runs(1, 3))
    assert check_quotes(merged, FIX.events) == []


async def test_an_evaluation_uses_the_computed_answer_and_never_retries_for_it() -> None:
    rubric = computed_rubric()
    model = FakeModel(FIX.findings, FIX.findings, FIX.findings)
    model.rubric = rubric
    done = await evaluate(model, rubric, FIX.events, with_runs(1, 3))
    assert isinstance(done, Evaluated)
    assert done.calls == 3
    for run in done.runs:
        assert run.findings.signals[SIGNAL].answer == "present"
