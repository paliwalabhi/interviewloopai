"""Gemini first, Haiku only when Gemini is out of quota, and the cap on every paid call."""

import asyncio
from collections.abc import Callable, Coroutine
from pathlib import Path

import httpx
import pytest
from fakes import Script, ok, stream
from pydantic import BaseModel

from interviewloop.models import chain as chaining
from interviewloop.models.base import (
    ChatMessage,
    InvalidModelOutput,
    ModelRequest,
    Provider,
    ProviderAuthError,
    ProviderServerError,
    ProviderTimeout,
    SpendCapReached,
    Usage,
)
from interviewloop.models.factory import build_chain, build_provider, new_guard
from interviewloop.models.spend import PriceTable, SpendGuard, estimate_input_tokens
from interviewloop.settings import Settings

pytestmark = pytest.mark.anyio


class Colours(BaseModel):
    colours: list[str]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def request() -> ModelRequest:
    return ModelRequest(
        system="s",
        messages=[ChatMessage(role="user", content="hi")],
        max_output_tokens=100,
    )


def settings(tmp_path: Path, cap: str = "5") -> Settings:
    return Settings(
        _env_file=None,
        GEMINI_API_KEY="g",
        ANTHROPIC_API_KEY="a",
        INTERVIEWLOOP_SPEND_DB_PATH=str(tmp_path / "spend.db"),
        INTERVIEWLOOP_SPEND_CAP_USD=cap,
    )


def chain(tmp_path: Path, gemini: Script, anthropic: Script, cap: str = "5"):  # type: ignore[no-untyped-def]
    def route(request: httpx.Request) -> httpx.Response:
        script = gemini if "googleapis" in request.url.host else anthropic
        return script.handler(request)

    cfg = settings(tmp_path, cap)
    client = httpx.AsyncClient(transport=httpx.MockTransport(route))

    async def no_sleep(_: float) -> None:
        return None

    return build_chain(
        "gemini:gemini-3.1-flash-lite", cfg, client, new_guard(cfg), sleep=no_sleep
    ), new_guard(cfg)


async def test_gemini_answers_and_haiku_is_never_called(tmp_path: Path) -> None:
    gemini, haiku = Script(ok("gemini", '{"colours": ["a"]}')), Script()
    provider, _ = chain(tmp_path, gemini, haiku)
    done = await provider.complete_json(request(), Colours)
    assert done.model == "gemini-3.1-flash-lite"
    assert haiku.requests == []


async def test_haiku_is_used_once_gemini_is_over_quota(tmp_path: Path) -> None:
    gemini = Script(*[httpx.Response(429) for _ in range(3)])
    haiku = Script(ok("anthropic", '{"colours": ["b"]}', 1000, 500))
    provider, guard = chain(tmp_path, gemini, haiku)
    done = await provider.complete_json(request(), Colours)
    assert done.model == "claude-haiku-5-5"
    assert guard.month_total_usd() == pytest.approx(0.00035)


async def test_a_watch_sees_a_call_that_went_to_the_fallback(tmp_path: Path) -> None:
    gemini = Script(ok("gemini", '{"colours": ["a"]}'), *[httpx.Response(429) for _ in range(3)])
    haiku = Script(ok("anthropic", '{"colours": ["b"]}'))
    provider, _ = chain(tmp_path, gemini, haiku)
    with chaining.watch_fallback() as first:
        await provider.complete_json(request(), Colours)
    with chaining.watch_fallback() as second:
        await provider.complete_json(request(), Colours)
    assert (first.used, second.used) == (False, True)


async def test_a_watch_sees_a_stream_that_went_to_the_fallback(tmp_path: Path) -> None:
    gemini = Script(*[httpx.Response(429) for _ in range(3)])
    haiku = Script(stream("anthropic", ["Hi"], 20, 5))
    provider, _ = chain(tmp_path, gemini, haiku)
    with chaining.watch_fallback() as use:
        _ = [c async for c in provider.stream_text(request())]
    assert use.used


async def test_other_gemini_errors_do_not_start_paid_calls(tmp_path: Path) -> None:
    for status, error in [(500, ProviderServerError), (401, ProviderAuthError)]:
        gemini = Script(*[httpx.Response(status) for _ in range(3)])
        haiku = Script()
        provider, _ = chain(tmp_path, gemini, haiku)
        with pytest.raises(error):
            await provider.complete_json(request(), Colours)
        assert haiku.requests == []


async def test_the_cap_stops_the_fallback(tmp_path: Path) -> None:
    gemini = Script(*[httpx.Response(429) for _ in range(3)])
    haiku = Script()
    provider, _ = chain(tmp_path, gemini, haiku, cap="0")
    with pytest.raises(SpendCapReached):
        await provider.complete_json(request(), Colours)
    assert haiku.requests == []


async def test_stream_falls_back_before_the_first_chunk(tmp_path: Path) -> None:
    gemini = Script(*[httpx.Response(429) for _ in range(3)])
    haiku = Script(stream("anthropic", ["Hi", " there"], 20, 5))
    provider, guard = chain(tmp_path, gemini, haiku)
    got = [c async for c in provider.stream_text(request())]
    assert "".join(got) == "Hi there"
    assert guard.month_total_usd() > 0


async def test_stream_usage_is_recorded_from_the_provider(tmp_path: Path) -> None:
    gemini = Script(stream("gemini", ["ok"], 100, 10))
    provider, guard = chain(tmp_path, gemini, Script())
    _ = [c async for c in provider.stream_text(request())]
    assert guard.month_total_usd() == 0


async def test_a_billed_reply_that_does_not_parse_is_still_counted(tmp_path: Path) -> None:
    gemini = Script(*[httpx.Response(429) for _ in range(3)])
    haiku = Script(ok("anthropic", "this is not JSON", 1000, 500))
    provider, guard = chain(tmp_path, gemini, haiku)
    with pytest.raises(InvalidModelOutput):
        await provider.complete_json(request(), Colours)
    assert guard.month_total_usd() == pytest.approx(0.00035)


async def test_a_call_that_times_out_counts_its_worst_case(tmp_path: Path) -> None:
    gemini = Script(*[httpx.Response(429) for _ in range(3)])
    haiku = Script(*[httpx.ReadTimeout("slow") for _ in range(3)])
    provider, guard = chain(tmp_path, gemini, haiku)
    with pytest.raises(ProviderTimeout):
        await provider.complete_json(request(), Colours)
    price = PriceTable.load().get("anthropic:claude-haiku-5-5")
    assert price is not None
    worst = Usage(input_tokens=estimate_input_tokens(request()), output_tokens=100)
    assert guard.month_total_usd() == pytest.approx(price.cost_micro(worst) / 1_000_000)


# One call of request() to Haiku: 1 token in and at most 100 out is at most 50 micro-USD.
WORST_USD = 0.00005


def paid(
    tmp_path: Path,
    reply: Callable[[httpx.Request], Coroutine[None, None, httpx.Response]],
    cap: str = "5",
) -> tuple[Provider, SpendGuard]:
    cfg = settings(tmp_path, cap)
    client = httpx.AsyncClient(transport=httpx.MockTransport(reply))

    async def no_sleep(_: float) -> None:
        return None

    guard = new_guard(cfg)
    return build_provider("anthropic:claude-haiku-5-5", cfg, client, guard, sleep=no_sleep), guard


def replies(
    *scripted: httpx.Response,
) -> Callable[[httpx.Request], Coroutine[None, None, httpx.Response]]:
    script = Script(*scripted)

    async def reply(request: httpx.Request) -> httpx.Response:
        return script.handler(request)

    return reply


async def test_two_calls_that_do_not_fit_together_end_with_one_refused(tmp_path: Path) -> None:
    waiting, release = asyncio.Event(), asyncio.Event()
    sent = 0

    async def reply(_: httpx.Request) -> httpx.Response:
        nonlocal sent
        sent += 1
        if sent == 1:
            waiting.set()
            await release.wait()
        return ok("anthropic", '{"colours": ["a"]}', 10, 20)

    provider, guard = paid(tmp_path, reply, cap="0.00007")
    first = asyncio.create_task(provider.complete_json(request(), Colours))
    await waiting.wait()
    try:
        with pytest.raises(SpendCapReached):
            await provider.complete_json(request(), Colours)
    finally:
        release.set()
        await first
    assert sent == 1
    assert guard.month_total_usd() == pytest.approx(0.000011)
    # The first call cost less than its worst case, so a call that fits is accepted again.
    await provider.complete_json(request(), Colours)


async def test_a_cancelled_json_call_keeps_its_worst_case(tmp_path: Path) -> None:
    waiting = asyncio.Event()

    async def reply(_: httpx.Request) -> httpx.Response:
        waiting.set()
        await asyncio.Event().wait()
        raise AssertionError("never answered")

    provider, guard = paid(tmp_path, reply)
    call = asyncio.create_task(provider.complete_json(request(), Colours))
    await waiting.wait()
    call.cancel()
    with pytest.raises(asyncio.CancelledError):
        await call
    assert guard.month_total_usd() == pytest.approx(WORST_USD)


async def test_a_reply_with_no_text_keeps_its_worst_case(tmp_path: Path) -> None:
    provider, guard = paid(tmp_path, replies(ok("anthropic", "", 1, 100)))
    with pytest.raises(InvalidModelOutput):
        await provider.complete_json(request(), Colours)
    assert guard.month_total_usd() == pytest.approx(WORST_USD)


async def test_a_reply_that_reports_no_usage_keeps_its_worst_case(tmp_path: Path) -> None:
    provider, guard = paid(tmp_path, replies(ok("anthropic", '{"colours": ["a"]}', 0, 0)))
    await provider.complete_json(request(), Colours)
    assert guard.month_total_usd() == pytest.approx(WORST_USD)


async def test_a_call_that_fails_keeps_its_worst_case(tmp_path: Path) -> None:
    provider, guard = paid(tmp_path, replies(*[httpx.Response(500) for _ in range(3)]))
    with pytest.raises(ProviderServerError):
        await provider.complete_json(request(), Colours)
    assert guard.month_total_usd() == pytest.approx(WORST_USD)


async def test_a_finished_stream_costs_what_the_provider_reported(tmp_path: Path) -> None:
    provider, guard = paid(tmp_path, replies(stream("anthropic", ["Hi", " there"], 20, 10)))
    assert [c async for c in provider.stream_text(request())] == ["Hi", " there"]
    assert guard.month_total_usd() == pytest.approx(0.000007)


async def test_a_stream_stopped_early_keeps_its_worst_case(tmp_path: Path) -> None:
    provider, guard = paid(tmp_path, replies(stream("anthropic", ["Hi", " there"], 20, 10)))
    async for _ in provider.stream_text(request()):
        break
    assert guard.month_total_usd() == pytest.approx(WORST_USD)


async def test_two_streams_at_once_are_each_charged_their_own_usage(tmp_path: Path) -> None:
    provider, guard = paid(
        tmp_path,
        replies(
            stream("anthropic", ["a", "b"], 1000, 50), stream("anthropic", ["c", "d"], 200, 10)
        ),
    )
    one, two = provider.stream_text(request()), provider.stream_text(request())
    assert [await anext(one), await anext(two)] == ["a", "c"]
    assert [c async for c in one] == ["b"]
    assert [c async for c in two] == ["d"]
    # 100 + 25 micro-USD for the first stream, 20 + 5 for the second.
    assert guard.month_total_usd() == pytest.approx(0.00015)
