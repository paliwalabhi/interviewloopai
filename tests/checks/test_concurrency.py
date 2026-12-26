import asyncio
from pathlib import Path

from oracle import Oracle
from test_checks import CTX

from interviewloop.checks.pacing import PacedProvider, Pacer
from interviewloop.checks.runner import plan_units, run_checks, unit_versions
from interviewloop.checks.store import RunStore
from interviewloop.checks.suite import CHECKS
from interviewloop.models.base import Completion, ModelRequest, T


class Slow(Oracle):
    """An oracle whose calls take time, and which records how many run at once."""

    def __init__(self) -> None:
        super().__init__(CTX)
        self.in_flight = 0
        self.peak = 0

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        try:
            await asyncio.sleep(0.002)
            return await super().complete_json(request, schema)
        finally:
            self.in_flight -= 1


def store(folder: Path) -> RunStore:
    return RunStore(folder, unit_versions(CTX, Oracle.spec))


def run_with(model: Oracle, folder: Path, concurrency: int, pace: float = 0.0) -> list[bool]:
    outcome = asyncio.run(
        run_checks(
            CTX,
            model,
            store(folder),
            CHECKS,
            concurrency=concurrency,
            pace_seconds=pace,
        )
    )
    return [r.passed for r in outcome.results]


def test_units_run_in_parallel_up_to_the_limit(tmp_path: Path) -> None:
    model = Slow()
    verdicts = run_with(model, tmp_path, concurrency=4)
    assert 1 < model.peak <= 4
    assert all(verdicts)
    assert model.calls == len(plan_units(CTX, CHECKS)) * 3


def test_one_worker_never_overlaps(tmp_path: Path) -> None:
    model = Slow()
    run_with(model, tmp_path, concurrency=1)
    assert model.peak == 1


def test_parallel_and_sequential_runs_give_the_same_verdicts(tmp_path: Path) -> None:
    assert run_with(Slow(), tmp_path / "a", 1) == run_with(Slow(), tmp_path / "b", 6)


def test_a_parallel_run_resumes_without_repeating_a_call(tmp_path: Path) -> None:
    first = Oracle(CTX)
    asyncio.run(run_checks(CTX, first, store(tmp_path), CHECKS, concurrency=4, stop_after_units=12))
    second = Oracle(CTX)
    asyncio.run(run_checks(CTX, second, store(tmp_path), CHECKS, concurrency=4))
    assert first.calls + second.calls == len(plan_units(CTX, CHECKS)) * 3


def test_the_pacer_spaces_call_starts_even_when_workers_race() -> None:
    now = 0.0
    starts: list[float] = []

    def clock() -> float:
        return now

    async def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    pacer = Pacer(4.0, clock=clock, sleep=sleep)

    async def call() -> None:
        await pacer.wait()
        starts.append(now)

    async def main() -> None:
        await asyncio.gather(*(call() for _ in range(5)))

    asyncio.run(main())
    assert len(starts) == 5
    assert all(
        b - a >= 4.0 - 1e-9 for a, b in zip(sorted(starts), sorted(starts)[1:], strict=False)
    )


def test_a_paced_provider_keeps_the_inner_spec() -> None:
    inner = Oracle(CTX)
    assert PacedProvider(inner, Pacer(1.0)).spec == inner.spec
