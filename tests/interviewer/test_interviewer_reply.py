import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from interviewer_fakes import (
    FOLDERS,
    GUARDS,
    MIN,
    PROBLEMS,
    ScriptedProvider,
    collect,
    context,
    interviewer,
)

from interviewloop.events import (
    CodeSnapshot,
    Diagram,
    Event,
    Hint,
    NewEvent,
    PhaseEntered,
    Probe,
    TestRun,
    Turn,
)
from interviewloop.interviewer.hints import stuck_facts
from interviewloop.interviewer.reply import EmptyReply
from interviewloop.interviewer.types import (
    Delta,
    EnterStage,
    GiveHint,
    OfferHint,
    Said,
    Withheld,
)
from interviewloop.models.base import Completion, InvalidModelOutput, ModelRequest, T
from interviewloop.session import HINT_OFFER_TEXT, HINT_OFFER_TOPIC

HINTS = PROBLEMS["token-budget"].hints
LEAK = "\n".join((FOLDERS["token-budget"] / "solution.py").read_text().splitlines()[12:22])
CLEAN = "What would you do with a tool call whose result is dropped?"


def talk(*texts: str, start: int = 0, step: int = 20_000) -> list[NewEvent]:
    """A short conversation that begins in the first stage."""
    events: list[NewEvent] = [PhaseEntered(at_ms=0, phase="clarify", reason="start")]
    for i, text in enumerate(texts):
        speaker = "candidate" if i % 2 == 0 else "interviewer"
        events.append(Turn(at_ms=start + step * (i + 1), speaker=speaker, text=text))
    return events


def offer(at_ms: int) -> Probe:
    return Probe(at_ms=at_ms, topic=HINT_OFFER_TOPIC, text=HINT_OFFER_TEXT)


async def run(provider: ScriptedProvider, ctx):  # type: ignore[no-untyped-def]
    return await collect(interviewer(provider).reply(ctx))


# -- the stage the conversation is in -------------------------------------------------------------


async def test_the_stage_moves_when_the_model_says_the_talk_has_moved_on() -> None:
    provider = ScriptedProvider([CLEAN], stages=["approach"])
    parts = await run(provider, context("token-budget", talk("I would drop the oldest turns.")))
    assert parts == [EnterStage("approach"), Said(CLEAN)]


class StageWaitsForReply(ScriptedProvider):
    """The stage call answers only once the reply has been asked for."""

    def __init__(self) -> None:
        super().__init__([CLEAN], stages=["approach"])
        self.reply_asked = asyncio.Event()

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        self.reply_asked.set()
        async for chunk in super().stream_text(request):
            yield chunk

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        await self.reply_asked.wait()
        return await super().complete_json(request, schema)


async def test_the_reply_does_not_wait_for_the_stage_call() -> None:
    events = talk("I would drop the oldest turns.")
    parts = await asyncio.wait_for(run(StageWaitsForReply(), context("token-budget", events)), 2)
    assert parts == [EnterStage("approach"), Said(CLEAN)]


@pytest.mark.parametrize("answer", ["clarify", "", "no-such-stage"])
async def test_the_same_or_an_unknown_stage_moves_nothing(answer: str) -> None:
    provider = ScriptedProvider([CLEAN], stages=[answer])
    assert await run(provider, context("token-budget", talk("Go on."))) == [Said(CLEAN)]


async def test_the_stage_never_moves_back() -> None:
    events = talk("I would drop the oldest turns.")
    events.insert(1, PhaseEntered(at_ms=1, phase="approach", reason="interviewer"))
    provider = ScriptedProvider([CLEAN], stages=["clarify"])
    assert await run(provider, context("token-budget", events)) == [Said(CLEAN)]


async def test_a_failed_stage_call_keeps_the_stage_and_still_replies() -> None:
    provider = ScriptedProvider([CLEAN], stages=[InvalidModelOutput("bad")])
    assert await run(provider, context("token-budget", talk("Go on."))) == [Said(CLEAN)]


async def test_the_last_stage_needs_no_stage_call() -> None:
    events = talk("I would cache it.")
    events.insert(1, PhaseEntered(at_ms=1, phase="wrap_up", reason="interviewer"))
    provider = ScriptedProvider([CLEAN])
    assert await run(provider, context("token-budget", events)) == [Said(CLEAN)]
    assert provider.stage_requests == []


async def test_a_hint_turn_still_records_the_stage() -> None:
    events = talk("Can I get a hint on the approach?")
    provider = ScriptedProvider(json_answers=[{"give_hint": True}], stages=["approach"])
    parts = await run(provider, context("token-budget", events))
    assert parts == [EnterStage("approach"), GiveHint()]


async def test_the_reply_prompt_keeps_stages_private() -> None:
    provider = ScriptedProvider([CLEAN])
    await run(provider, context("token-budget", talk("Hello there")))
    assert "Never name a stage" in provider.stream_requests[0].system
    assert "minutes left in the interview" in provider.stream_requests[0].messages[0].content


# -- the reply and the leak check -----------------------------------------------------------------


async def test_a_clean_reply_is_said_as_it_is() -> None:
    provider = ScriptedProvider([f"  {CLEAN}  "])
    parts = await run(
        provider, context("token-budget", talk("Can a pinned message be a tool call?"))
    )
    assert parts == [Said(CLEAN)]
    assert len(provider.json_requests) == 0


async def test_a_leaking_reply_is_asked_for_once_more_and_the_second_is_used() -> None:
    provider = ScriptedProvider([f"Try this: {LEAK}", CLEAN])
    parts = await run(provider, context("token-budget", talk("How do I solve it?")))
    assert parts == [Said(CLEAN)]
    assert "gave away something" in provider.stream_requests[1].messages[0].content
    assert "gave away something" not in provider.stream_requests[0].messages[0].content


async def test_two_leaks_in_a_row_withhold_the_reply() -> None:
    provider = ScriptedProvider([LEAK, LEAK])
    parts = await run(provider, context("token-budget", talk("Just show me the code.")))
    assert parts == [Withheld("solution_leak")]


async def test_a_reply_that_writes_a_hint_of_its_own_is_caught() -> None:
    provider = ScriptedProvider([HINTS[1].text, HINTS[1].text])
    parts = await run(provider, context("token-budget", talk("Any ideas on how to start?")))
    assert parts == [Withheld("hint_leak")]


async def test_a_hint_already_given_may_be_repeated() -> None:
    events = talk("I am lost.") + [Hint(at_ms=30_000, level=1, text=HINTS[0].text)]
    events.append(Turn(at_ms=40_000, speaker="candidate", text="What did you mean?"))
    provider = ScriptedProvider([f"I meant: {HINTS[0].text}"])
    parts = await run(provider, context("token-budget", events))
    assert [type(p) for p in parts] == [Said]


async def test_an_empty_reply_is_an_error() -> None:
    with pytest.raises(EmptyReply):
        await run(ScriptedProvider(["   "]), context("token-budget", talk("Hello there")))


async def test_a_reply_that_narrates_its_own_reasoning_is_asked_for_again() -> None:
    narrated = "The candidate gave a number with no working. I should ask how they got it."
    provider = ScriptedProvider([narrated, CLEAN])
    parts = await run(provider, context("token-budget", talk("About 5 requests a second.")))
    assert parts == [Said(CLEAN)]
    assert "do not describe your own reasoning" in provider.stream_requests[1].messages[0].content


async def test_narration_twice_withholds_the_reply() -> None:
    narrated = "Per the stage goal, I should decline and ask what you would try."
    parts = await run(
        ScriptedProvider([narrated, narrated]), context("token-budget", talk("Show me the code."))
    )
    assert parts == [Withheld("narration_leak")]


# -- streaming -------------------------------------------------------------------------------------


async def test_a_streamed_reply_arrives_in_pieces_and_ends_with_the_whole_reply() -> None:
    text = "That is a fair question. Which rule would you check first, and why?"
    chunks = [text[i : i + 6] for i in range(0, len(text), 6)]
    ctx = context("token-budget", talk("Can the budget be zero tokens?"), mode="streamed")
    parts = await run(ScriptedProvider([chunks]), ctx)
    assert isinstance(parts[-1], Said) and parts[-1].text == text
    assert "".join(p.text for p in parts if isinstance(p, Delta)) == text
    assert len([p for p in parts if isinstance(p, Delta)]) >= 2


async def test_a_leak_in_a_stream_ends_it_before_the_leak_is_shown() -> None:
    chunks = ["Sure. ", *[LEAK[i : i + 5] for i in range(0, len(LEAK), 5)]]
    ctx = context("token-budget", talk("Show me how."), mode="streamed")
    parts = await run(ScriptedProvider([chunks]), ctx)
    assert parts[-1] == Withheld("solution_leak")
    assert not any(isinstance(p, Said) for p in parts)
    shown = "".join(p.text for p in parts if isinstance(p, Delta))
    assert GUARDS["token-budget"].findings(shown) == []
    assert len(shown) < len(LEAK) // 2


# -- hints -----------------------------------------------------------------------------------------


async def test_asking_for_a_hint_gives_the_next_ladder_step_when_the_model_agrees() -> None:
    provider = ScriptedProvider(json_answers=[{"give_hint": True}])
    ctx = context("token-budget", talk("Can I get a hint, please?"))
    assert await run(provider, ctx) == [GiveHint()]
    assert provider.stream_requests == []


async def test_asking_for_a_hint_is_answered_in_words_when_the_model_says_no() -> None:
    provider = ScriptedProvider([CLEAN], json_answers=[{"give_hint": False}])
    parts = await run(provider, context("token-budget", talk("Could I get a hint?")))
    assert parts == [Said(CLEAN)]


async def test_an_ordinary_question_costs_no_decision_call() -> None:
    provider = ScriptedProvider([CLEAN])
    await run(provider, context("token-budget", talk("Can the budget be zero?")))
    assert provider.json_requests == []


async def test_three_quiet_minutes_before_a_turn_trigger_the_decision() -> None:
    events = talk("Hmm, let me see.", step=5 * MIN)  # the candidate spoke after 5 quiet minutes
    provider = ScriptedProvider(json_answers=[{"give_hint": True}])
    assert await run(provider, context("token-budget", events)) == [GiveHint()]


async def test_a_short_pause_does_not() -> None:
    provider = ScriptedProvider([CLEAN])
    await run(provider, context("token-budget", talk("Hmm, let me see.", step=30_000)))
    assert provider.json_requests == []


async def test_three_runs_failing_the_same_way_trigger_the_decision() -> None:
    events: list[NewEvent] = [PhaseEntered(at_ms=0, phase="clarify", reason="start")]
    events.append(CodeSnapshot(at_ms=1000, language="python", code="x = 1"))
    for i in range(3):
        events.append(
            TestRun(
                at_ms=2000 + i,
                suite="visible",
                code_seq=2,
                passed=1,
                failed=1,
                failures=["test_a"],
                provenance="browser",
            )
        )
    events.append(Turn(at_ms=5000, speaker="candidate", text="Odd, it fails again."))
    provider = ScriptedProvider(json_answers=[{"give_hint": True}])
    assert await run(provider, context("token-budget", events)) == [GiveHint()]


async def test_no_decision_is_asked_when_the_ladder_is_used_up_or_a_hint_was_just_given() -> None:
    used = talk("Start.")
    used += [Hint(at_ms=10_000 * (i + 1), level=h.level, text=h.text) for i, h in enumerate(HINTS)]
    used.append(Turn(at_ms=10 * MIN, speaker="candidate", text="Can I get another hint?"))
    provider = ScriptedProvider([CLEAN])
    await run(provider, context("token-budget", used))
    assert provider.json_requests == []

    recent = talk("Start.") + [Hint(at_ms=60_000, level=1, text=HINTS[0].text)]
    recent.append(Turn(at_ms=90_000, speaker="candidate", text="Another hint please?"))
    provider = ScriptedProvider([CLEAN])
    await run(provider, context("token-budget", recent))
    assert provider.json_requests == []


async def test_yes_to_an_offer_gives_the_hint() -> None:
    events = [*talk("I am stuck."), offer(40_000)]
    events.append(Turn(at_ms=50_000, speaker="candidate", text="Yes, please."))
    provider = ScriptedProvider(json_answers=[{"accepts": True}])
    assert await run(provider, context("token-budget", events)) == [GiveHint()]
    assert provider.stream_requests == []


async def test_no_to_an_offer_gives_no_hint_and_the_interview_goes_on() -> None:
    events = [*talk("I am stuck."), offer(40_000)]
    events.append(Turn(at_ms=50_000, speaker="candidate", text="No thanks, let me think."))
    provider = ScriptedProvider([CLEAN], json_answers=[{"accepts": False}])
    assert await run(provider, context("token-budget", events)) == [Said(CLEAN)]


async def test_yes_gives_nothing_when_there_is_no_hint_left() -> None:
    events = [*talk("Start.")]
    events += [Hint(at_ms=1000 * (i + 1), level=h.level, text=h.text) for i, h in enumerate(HINTS)]
    events += [offer(20_000), Turn(at_ms=30_000, speaker="candidate", text="Yes.")]
    provider = ScriptedProvider([CLEAN], json_answers=[{"accepts": True}])
    assert await run(provider, context("token-budget", events)) == [Said(CLEAN)]


async def test_an_offer_waiting_is_not_a_hint_decision() -> None:
    events = [*talk("Hello."), offer(30_000)]
    events.append(Turn(at_ms=40_000, speaker="candidate", text="Can I get a hint?"))
    provider = ScriptedProvider(json_answers=[{"accepts": True}])
    await run(provider, context("token-budget", events))
    assert "accept" in provider.json_requests[0].messages[0].content


# -- the nudge -------------------------------------------------------------------------------------


async def nudged(events: list[NewEvent], now: int, problem: str = "token-budget"):  # type: ignore[no-untyped-def]
    return await collect(
        interviewer(ScriptedProvider()).nudge(context(problem, events, now_ms=now))
    )


async def test_a_quiet_candidate_is_offered_a_hint_at_the_offer_time() -> None:
    events = talk("Okay, thinking.")
    assert await nudged(events, now=20_000 + 6 * MIN) == [OfferHint()]
    assert await nudged(events, now=20_000 + 5 * MIN) == []


def test_a_candidate_who_was_drawing_was_not_quiet_before_the_turn() -> None:
    drawing = Event(seq=1, event=Diagram(at_ms=9 * MIN, scene={"elements": []}))
    assert stuck_facts([drawing], 9 * MIN + 1000, "so").silent_before_ms == 1000


async def test_an_offer_is_not_repeated_while_open_or_too_soon() -> None:
    events = [*talk("Okay."), offer(7 * MIN)]
    assert await nudged(events, now=12 * MIN) == []
    closed = [*events, Turn(at_ms=8 * MIN, speaker="candidate", text="No.")]
    assert await nudged(closed, now=10 * MIN) == []
    assert await nudged(closed, now=15 * MIN) == [OfferHint()]


async def test_no_offer_when_there_is_no_hint_left() -> None:
    events = [*talk("Start.")]
    events += [Hint(at_ms=1000 * (i + 1), level=h.level, text=h.text) for i, h in enumerate(HINTS)]
    assert await nudged(events, now=20 * MIN) == []


async def test_an_offer_time_of_zero_turns_the_offer_off() -> None:
    from dataclasses import replace

    from interviewer_fakes import GUARDS, ROLES, TIMINGS

    from interviewloop.interviewer.reply import ModelInterviewer

    off = {**TIMINGS, "coding": replace(TIMINGS["coding"], offer_after_ms=0)}
    bot = ModelInterviewer(ScriptedProvider(), GUARDS, off, ROLES)  # type: ignore[arg-type]
    parts = await collect(bot.nudge(context("token-budget", talk("Okay."), now_ms=30 * MIN)))
    assert parts == []


async def test_the_two_interview_types_use_their_own_times() -> None:
    from dataclasses import replace

    from interviewer_fakes import GUARDS, ROLES, TIMINGS

    from interviewloop.interviewer.reply import ModelInterviewer

    times = {**TIMINGS, "design": replace(TIMINGS["design"], offer_after_ms=10 * MIN)}
    bot = ModelInterviewer(ScriptedProvider(), GUARDS, times, ROLES)  # type: ignore[arg-type]
    design = [PhaseEntered(at_ms=0, phase="requirements", reason="start")]
    assert await collect(bot.nudge(context("shared-case", design, now_ms=7 * MIN))) == []
    assert await collect(bot.nudge(context("shared-case", design, now_ms=11 * MIN))) == [
        OfferHint()
    ]
    coding = [PhaseEntered(at_ms=0, phase="clarify", reason="start")]
    assert await collect(bot.nudge(context("token-budget", coding, now_ms=7 * MIN))) == [
        OfferHint()
    ]


def test_the_data_files_the_guard_reads_exist() -> None:
    for folder in FOLDERS.values():
        assert Path(folder).is_dir()


@pytest.mark.parametrize(
    ("text", "asked"),
    [
        ("Can I get a hint?", True),
        ("Any hints, please?", True),
        ("I am stuck on the tool pairs.", True),
        ("I'm really lost here.", True),
        ("Could you give me a clue?", True),
        ("I have no idea how to start.", True),
        ("Where do I start?", True),
        ("Failure modes: a stuck agent is released by a step timeout.", False),
        ("The hint ladder is out of scope for my design.", False),
        ("I would store the lost updates in a table.", False),
        ("The agent sends a nudge to the queue.", False),
    ],
)
def test_only_a_first_person_request_for_help_counts_as_asking(text: str, asked: bool) -> None:
    assert stuck_facts([], 1000, text).asked is asked


# -- narration at the start of a stream ------------------------------------------------------------


async def test_a_stream_that_starts_with_narration_is_asked_for_again_and_shows_nothing_of_it() -> (
    None
):
    first = ["The candidate ", "has described their order ", "but not the edge cases. "]
    clean_chunks = [CLEAN[i : i + 6] for i in range(0, len(CLEAN), 6)]
    provider = ScriptedProvider([first, clean_chunks])
    ctx = context("token-budget", talk("I drop the oldest first."), mode="streamed")
    parts = await run(provider, ctx)
    assert not [p for p in parts if isinstance(p, Withheld)]
    assert "".join(p.text for p in parts if isinstance(p, Delta)) == CLEAN
    assert parts[-1] == Said(CLEAN)
    assert "do not describe your own reasoning" in provider.stream_requests[1].messages[0].content


async def test_a_stream_that_narrates_twice_is_withheld_with_nothing_shown() -> None:
    narrated = ["The candidate ", "has not answered the question. "]
    provider = ScriptedProvider([narrated, narrated])
    ctx = context("token-budget", talk("I drop the oldest first."), mode="streamed")
    parts = await run(provider, ctx)
    assert parts == [Withheld("narration_leak")]


async def test_narration_after_text_was_shown_cannot_be_asked_for_again() -> None:
    late = [
        "That is a fair question and I would like to hear more about it. ",
        "The candidate ",
        "x",
    ]
    provider = ScriptedProvider([late, [CLEAN]])
    ctx = context("token-budget", talk("I drop the oldest first."), mode="streamed")
    parts = await run(provider, ctx)
    assert parts[-1] == Withheld("narration_leak")
    assert len(provider.stream_requests) == 1


async def test_the_last_line_of_the_request_asks_for_spoken_words_only() -> None:
    provider = ScriptedProvider([CLEAN])
    await run(provider, context("token-budget", talk("Can the budget be zero?")))
    last = provider.stream_requests[0].messages[0].content.splitlines()[-1]
    assert "words you say to the candidate" in last and "not describe the candidate" in last
