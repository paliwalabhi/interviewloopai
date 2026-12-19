import pytest
from fake_model import FakeModel, load_fixture

from interviewloop.content_format import Rubric
from interviewloop.evaluator.evaluate import Evaluated, evaluate
from interviewloop.evaluator.facts import Facts
from interviewloop.evaluator.findings import NotAssessed, Present
from interviewloop.evaluator.stages import apply_stage_rule, unreached_signals

pytestmark = pytest.mark.anyio

FIX = load_fixture()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def staged(stage: str) -> Rubric:
    """The fixture rubric with the signal ``a_ask`` tied to ``stage``."""
    signals = tuple(
        s.model_copy(update={"stage": stage}) if s.id == "a_ask" else s for s in FIX.rubric.signals
    )
    return FIX.rubric.model_copy(update={"signals": signals})


def reached(*stages: str) -> Facts:
    return FIX.facts.model_copy(update={"stages_reached": stages})


def test_a_signal_in_an_unreached_stage_is_not_assessed() -> None:
    rubric = staged("wrap_up")
    assert unreached_signals(rubric, reached("code")) == ("a_ask",)
    assert unreached_signals(rubric, reached("code", "wrap_up")) == ()


def test_signals_without_a_stage_are_never_overridden() -> None:
    assert unreached_signals(FIX.rubric, reached()) == ()
    assert apply_stage_rule(FIX.findings, FIX.rubric, reached()) == FIX.findings


def test_the_model_answer_is_replaced_whatever_it_said() -> None:
    assert isinstance(FIX.findings.signals["a_ask"], Present)
    result = apply_stage_rule(FIX.findings, staged("wrap_up"), reached("code"))
    assert result.signals["a_ask"] == NotAssessed(answer="not_assessed")
    others = {k: v for k, v in result.signals.items() if k != "a_ask"}
    assert others == {k: v for k, v in FIX.findings.signals.items() if k != "a_ask"}


async def test_an_evaluation_scores_the_replaced_answer() -> None:
    model = FakeModel(FIX.findings, FIX.findings, FIX.findings)
    done = await evaluate(model, staged("wrap_up"), FIX.events, reached("code"))
    assert isinstance(done, Evaluated)
    for run in done.runs:
        assert run.findings.signals["a_ask"].answer == "not_assessed"


async def test_a_bad_quote_on_a_replaced_signal_costs_no_retry() -> None:
    bad = FIX.findings.model_copy(deep=True)
    data = bad.model_dump()
    data["signals"]["a_ask"]["evidence"][0]["quote"] = "words the candidate never said"
    bad = type(bad).model_validate(data)
    model = FakeModel(bad, bad, bad)
    done = await evaluate(model, staged("wrap_up"), FIX.events, reached("code"))
    assert isinstance(done, Evaluated)
    assert done.calls == 3
