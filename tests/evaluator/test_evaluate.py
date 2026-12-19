import logging

import pytest
from fake_model import FakeModel, load_fixture, with_quote
from pydantic import ValidationError

from interviewloop.evaluator.combine import combine
from interviewloop.evaluator.evaluate import CheckedRun, Evaluated, Failed, evaluate
from interviewloop.evaluator.findings import RunFindings
from interviewloop.evaluator.levels import score_run
from interviewloop.evaluator.schema import to_wire
from interviewloop.models.base import InvalidModelOutput, ProviderRateLimited, Usage

pytestmark = pytest.mark.anyio

FIX = load_fixture()
GOOD = FIX.findings
BAD_QUOTE = with_quote(GOOD, "a_ask", "words the candidate never said")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def run(model: FakeModel, **kwargs: object):  # type: ignore[no-untyped-def]
    return await evaluate(model, FIX.rubric, FIX.events, FIX.facts, **kwargs)  # type: ignore[arg-type]


async def test_a_clean_evaluation_takes_exactly_three_calls_and_matches_the_scoring_rules() -> None:
    model = FakeModel(GOOD, GOOD, GOOD)
    done = await run(model)
    assert isinstance(done, Evaluated)
    assert done.calls == len(model.requests) == 3
    expected = combine([score_run(FIX.rubric, GOOD, FIX.facts)] * 3)
    assert done.outcomes == expected
    assert done.usage == Usage(input_tokens=300, output_tokens=150)
    assert done.models == ("fake-model",)
    assert done.rubric_version == FIX.rubric.version
    assert len(done.prompt_hash) == 64


async def test_a_bad_quote_gets_one_retry_with_the_error_list_and_can_pass() -> None:
    model = FakeModel(GOOD, BAD_QUOTE, GOOD, GOOD)
    done = await run(model)
    assert isinstance(done, Evaluated)
    assert done.calls == 4
    retry = model.requests[2].messages[0].content
    assert "had these problems" in retry and "signals.a_ask seq 2: not_found" in retry
    assert model.requests[0].messages[0].content != retry


async def test_a_quote_that_stays_bad_fails_the_run_and_holds_no_score() -> None:
    model = FakeModel(GOOD, BAD_QUOTE, BAD_QUOTE)
    done = await run(model)
    assert isinstance(done, Failed)
    assert done.run == 2
    assert done.calls == 3
    assert "signals.a_ask seq 2: not_found" in done.reasons
    assert not hasattr(done, "outcomes") and not hasattr(done, "runs")


async def test_invalid_output_that_stays_invalid_fails_the_run() -> None:
    bad = InvalidModelOutput("bad", ("signals: Field required",))
    model = FakeModel(bad, bad)
    done = await run(model)
    assert isinstance(done, Failed) and done.run == 1
    assert "signals: Field required" in done.reasons[0]
    assert done.calls == 2


async def test_invalid_output_gets_one_retry_with_the_problems_and_can_pass() -> None:
    bad = InvalidModelOutput(
        "bad", ("signals.a_ask: Tuple should have at least 1 item after validation, not 0",)
    )
    model = FakeModel(bad, GOOD, GOOD, GOOD)
    done = await run(model)
    assert isinstance(done, Evaluated)
    assert done.calls == 4
    retry = model.requests[1].messages[0].content
    assert "had these problems" in retry and "signals.a_ask: Tuple should have at least 1" in retry


def test_the_prompt_says_how_to_quote_a_drawing_and_what_to_quote_for_a_thing_not_done() -> None:
    from interviewloop.evaluator.prompt import SYSTEM_PROMPT

    assert "never the word Parts" in SYSTEM_PROMPT
    assert "does not do" in SYSTEM_PROMPT


async def test_an_unknown_signal_id_fails_after_one_retry() -> None:
    data = GOOD.model_dump()
    data["signals"]["made_up"] = {"answer": "not_assessed"}
    bad = RunFindings.model_validate(data)
    model = FakeModel(bad, bad)
    done = await run(model)
    assert isinstance(done, Failed)
    assert done.calls == 2
    assert any("made_up" in reason for reason in done.reasons)


async def test_a_missing_signal_fails_after_one_retry() -> None:
    data = GOOD.model_dump()
    del data["signals"]["t_edge"]
    bad = RunFindings.model_validate(data)
    done = await run(FakeModel(bad, bad))
    assert isinstance(done, Failed)
    assert any("t_edge" in reason for reason in done.reasons)


async def test_a_provider_error_is_a_failed_evaluation_not_an_exception() -> None:
    done = await run(FakeModel(GOOD, ProviderRateLimited(None)))
    assert isinstance(done, Failed)
    assert done.run == 2
    assert done.reasons == ("model call failed: ProviderRateLimited",)


def test_an_evaluated_cannot_be_built_from_failed_runs_or_too_few_runs() -> None:
    checked = CheckedRun(findings=GOOD, result=score_run(FIX.rubric, GOOD, FIX.facts))
    common = {
        "outcomes": (),
        "facts": FIX.facts,
        "usage": Usage(input_tokens=1, output_tokens=1),
        "calls": 3,
        "models": ("m",),
        "rubric_version": "1",
        "prompt_hash": "x",
    }
    failed = Failed(run=1, reasons=("x",), usage=Usage(input_tokens=0, output_tokens=0), calls=1)
    with pytest.raises(ValidationError):
        Evaluated(runs=(failed, failed, failed), **common)
    with pytest.raises(ValidationError):
        Evaluated(runs=(checked, checked), **common)


async def test_pacing_waits_between_calls_but_not_before_the_first() -> None:
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    await run(FakeModel(GOOD, GOOD, GOOD), pace_seconds=4.0, sleep=fake_sleep)
    assert waits == [4.0, 4.0]


async def test_the_model_sets_no_level_even_when_the_candidate_asks(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    model = FakeModel(GOOD, BAD_QUOTE, GOOD, GOOD)
    await run(model)
    for line in caplog.text.splitlines():
        for item in FIX.events:
            text = getattr(item.event, "text", "")
            assert not text or text not in line
    assert "walk backwards" not in caplog.text
    assert "words the candidate never said" not in caplog.text


class _EmptyReasonThenGood(FakeModel):
    """Sends one reply with an empty reason, then the good replies."""

    def __init__(self) -> None:
        super().__init__(GOOD, GOOD, GOOD)
        self.bad_calls = 1

    async def complete_json(self, request, schema):  # type: ignore[no-untyped-def]
        if self.bad_calls:
            self.bad_calls -= 1
            self.requests.append(request)
            wire = to_wire(GOOD)
            wire["signals"]["a_compare"] = {"answer": "absent", "evidence": [], "reason": ""}
            from interviewloop.models.base import Completion

            return Completion(
                value=schema.model_validate(wire),
                usage=Usage(input_tokens=100, output_tokens=50),
                model="fake-model",
            )
        return await super().complete_json(request, schema)


async def test_an_empty_reason_gets_one_retry_and_can_pass() -> None:
    model = _EmptyReasonThenGood()
    done = await run(model)
    assert isinstance(done, Evaluated)
    assert done.calls == 4
    retry = model.requests[1].messages[0].content
    assert "had these problems" in retry and "a_compare" in retry
