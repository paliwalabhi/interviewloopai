"""Scoring a session that asked several questions: each question on its own events and rubric."""

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from fake_model import FakeModel, load_fixture  # noqa: E402

from interviewloop.api.scorecard import build_scorecard  # noqa: E402
from interviewloop.content_format import JobLevel, Problem, Rubric  # noqa: E402
from interviewloop.evaluator.evaluate import (  # noqa: E402
    Failed,
    QuestionEvaluated,
    QuestionsEvaluated,
    SessionEvaluation,
)
from interviewloop.evaluator.findings import RunFindings  # noqa: E402
from interviewloop.evaluator.levels import overall_level_of_questions  # noqa: E402
from interviewloop.evaluator.store import EvaluationStore, StoredEvaluation  # noqa: E402
from interviewloop.events import Event, QuestionStarted, TestRun  # noqa: E402
from interviewloop.models.base import InvalidModelOutput  # noqa: E402
from interviewloop.session import FakeClock  # noqa: E402

FIX = load_fixture()
GOOD = FIX.findings
SECOND: Problem = FIX.problem.model_copy(update={"id": "mini-coding-2", "title": "Second"})
SECOND_RUBRIC: Rubric = FIX.rubric.model_copy(update={"problem_id": SECOND.id})
SHIFT = len(FIX.events) + 1  # the question_started event sits between the two questions


def two_question_log() -> list[Event]:
    """The fixture's events as the first question, then the same again as the second."""
    events = list(FIX.events)
    started = QuestionStarted(at_ms=10_000, index=1, problem_id=SECOND.id, reason="candidate")
    events.append(Event(seq=SHIFT, event=started))
    for item in FIX.events:
        body = item.event.model_copy(update={"at_ms": 10_000 + item.event.at_ms})
        if isinstance(body, TestRun):
            body = body.model_copy(update={"code_seq": body.code_seq + SHIFT})
        events.append(Event(seq=item.seq + SHIFT, event=body))
    return events


def shifted(findings: RunFindings, by: int) -> RunFindings:
    """The same answers, quoting the same words at seqs moved by ``by``."""
    data = findings.model_dump()
    for answer in data["signals"].values():
        for quote in answer.get("evidence", []):
            quote["seq"] += by
    for strength in data["unscored_strengths"]:
        for quote in strength["evidence"]:
            quote["seq"] += by
    return RunFindings.model_validate(data)


def score(
    tmp_path: Path, events: list[Event], *replies: RunFindings | Exception
) -> tuple[FakeModel, SessionEvaluation]:
    fake = FakeModel(*replies)
    fake.rubric = FIX.rubric

    @asynccontextmanager
    async def source(spec: str) -> AsyncIterator[FakeModel]:
        yield fake

    rubrics: dict[str, dict[JobLevel, Rubric]] = {
        FIX.problem.id: {"senior": FIX.rubric},
        SECOND.id: {"senior": SECOND_RUBRIC},
    }
    store = EvaluationStore(tmp_path / "e.db")

    async def run() -> None:
        from interviewloop.evaluator.job import Scoring

        scoring = Scoring(store, rubrics, source, "fake:a", FakeClock(0))
        assert scoring.start("s1", "fake:a", events, [FIX.problem, SECOND])
        while scoring.is_running("s1"):
            await asyncio.sleep(0.01)

    asyncio.run(run())
    stored = store.latest("s1")
    assert stored is not None
    # What was stored reads back the same.
    assert store.get("s1", stored.id) == stored
    return fake, stored.evaluation


def test_each_question_is_scored_on_its_own_events_with_its_own_rubric(tmp_path: Path) -> None:
    second = shifted(GOOD, SHIFT)
    fake, evaluation = score(tmp_path, two_question_log(), GOOD, GOOD, GOOD, second, second, second)
    assert isinstance(evaluation, QuestionsEvaluated)
    assert [(q.index, q.problem_id) for q in evaluation.questions] == [
        (0, FIX.problem.id),
        (1, SECOND.id),
    ]
    assert len(fake.requests) == 6
    assert evaluation.calls == 6
    assert evaluation.models == ("fake-model",)
    # The second question's prompt holds only its own events.
    later = fake.requests[3].messages[-1].content
    assert f'seq="{SHIFT + 2}"' in later and 'seq="2"' not in later
    first, other = (q.evaluation for q in evaluation.questions)
    assert first is not None and other is not None
    assert [o.level for o in first.outcomes] == [o.level for o in other.outcomes]


def test_a_question_never_reached_is_not_scored_and_no_model_is_asked(tmp_path: Path) -> None:
    fake, evaluation = score(tmp_path, list(FIX.events), GOOD, GOOD, GOOD)
    assert isinstance(evaluation, QuestionsEvaluated)
    assert len(fake.requests) == 3
    assert evaluation.questions[1] == QuestionEvaluated(
        index=1, problem_id=SECOND.id, evaluation=None
    )


def test_one_failed_question_fails_the_whole_evaluation(tmp_path: Path) -> None:
    broken = InvalidModelOutput("no", ("bad",))
    second = shifted(GOOD, SHIFT)
    _, evaluation = score(
        tmp_path,
        two_question_log(),
        GOOD,
        GOOD,
        GOOD,
        second,
        broken,
        broken,
        broken,
        broken,
        broken,
        broken,
    )
    assert isinstance(evaluation, Failed)
    assert evaluation.reasons
    assert all(r.startswith("question 2 (Second): ") for r in evaluation.reasons)


def test_the_scorecard_shows_each_question_and_one_overall_level(tmp_path: Path) -> None:
    _, evaluation = score(tmp_path, list(FIX.events), GOOD, GOOD, GOOD)
    stored = StoredEvaluation(
        id=1, session_id="s1", created_at_ms=5, model_spec="fake:a", evaluation=evaluation
    )
    card = build_scorecard(
        stored,
        {FIX.problem.id: FIX.rubric, SECOND.id: SECOND_RUBRIC},
        list(FIX.events),
        titles={FIX.problem.id: FIX.problem.title, SECOND.id: "Second"},
    )
    assert card.status == "evaluated"
    assert card.dimensions == [] and card.rubric_id == ""
    first, second = card.questions
    # Each question says its own, and one never reached says nothing.
    assert card.hidden_tests is None and second.hidden_tests is None
    assert first.hidden_tests is not None and first.hidden_tests.status != "not_used"
    assert (first.reached, first.title, first.rubric_id) == (True, FIX.problem.title, FIX.rubric.id)
    assert (second.reached, second.title, second.dimensions) == (False, "Second", [])
    levels = [d.level for d in first.dimensions]
    assert card.overall.level == overall_level_of_questions([levels, None])
    assert card.overall.areas == len(levels)
    assert card.integrity.paste_count == 1


def test_each_question_keeps_the_wording_it_was_scored_with(tmp_path: Path) -> None:
    second = shifted(GOOD, SHIFT)
    log = two_question_log()
    _, evaluation = score(tmp_path, log, GOOD, GOOD, GOOD, second, second, second)
    stored = StoredEvaluation(
        id=1, session_id="s1", created_at_ms=5, model_spec="fake:a", evaluation=evaluation
    )
    renamed = tuple(
        d.model_copy(update={"name": f"New {d.name}"}) for d in SECOND_RUBRIC.dimensions
    )
    edited = SECOND_RUBRIC.model_copy(
        update={"id": "other", "version": "next", "dimensions": renamed, "caps": ()}
    )
    before = build_scorecard(stored, {FIX.problem.id: FIX.rubric, SECOND.id: SECOND_RUBRIC}, log)
    after = build_scorecard(stored, {FIX.problem.id: FIX.rubric, SECOND.id: edited}, log)
    assert after == before
    assert after.status == "evaluated"
    assert [q.wording_from_version for q in after.questions] == [None, None]


@pytest.mark.parametrize(
    ("questions", "level"),
    [
        ([[4, 4], [2, 2, 2, 2]], 3),  # each question weighs the same: (4 + 2) / 2
        ([[4, None], None], 1),  # not assessed and not reached count as 1: (2.5 + 1) / 2
        ([[3, 3], [3]], 3),
        ([[None, None], None], None),  # nothing assessed anywhere
        ([None, None], None),
    ],
)
def test_the_overall_level_of_several_questions(
    questions: list[list[int | None] | None], level: int | None
) -> None:
    assert overall_level_of_questions(questions) == level
