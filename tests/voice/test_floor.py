"""The turn-taking core: one timeline for each rule, each run with and without interim text."""

import time
from collections.abc import Callable
from dataclasses import replace

import pytest
from voice_sim import (
    Sim,
    kinds,
    on_track,
    said,
    simulate,
    speak,
    speech_end,
)

from interviewloop.interviewer.listener import Assessment, Judgement
from interviewloop.speech.base import Final, Interim, SpeechEvent, SpeechStarted, SpeechStopped
from interviewloop.voice import policy
from interviewloop.voice.floor import (
    Announce,
    Check,
    CodeChanged,
    CommitSaid,
    Draft,
    DropDraft,
    EchoDropped,
    Ending,
    Heard,
    Input,
    MovingOn,
    RecordTurn,
    Stop,
    Tick,
    initial,
    step,
)

INTERIMS = pytest.mark.parametrize("interims", [True, False], ids=["interim", "no-interim"])

POINT = "I would keep one version number on each case and reject a stale write"
LONG = " ".join(f"word{i}" for i in range(120))


def drift(
    kind: Assessment, redirect: str = "The statement says refunds move real money. How?"
) -> Judgement:
    return Judgement(assessment=kind, finished=True, reason="drift", redirect=redirect)


@INTERIMS
def test_the_listener_is_checked_every_45_words_and_at_a_pause_one_at_a_time(
    interims: bool,
) -> None:
    actions = simulate(speak(0, LONG), until_ms=70_000, sim=Sim(interims=interims))
    checks = kinds(actions, Check)
    assert checks
    if interims:
        assert checks[0][0] < speech_end(0, LONG) - 900  # while they were still talking
        assert len(checks[0][1].newest.split()) >= policy.CHECK_EVERY_WORDS  # type: ignore[union-attr]
    # One in flight: a new check never starts within a judgement's time of the last.
    starts = [at for at, _ in checks]
    assert all(b - a >= 1000 for a, b in zip(starts, starts[1:], strict=False))
    # Every word is checked once, in order.
    words = " ".join(c.newest for _, c in checks).split()  # type: ignore[union-attr]
    assert words == LONG.split()


@INTERIMS
def test_a_question_is_answered_as_soon_as_it_is_judged(interims: bool) -> None:
    question = "How many agents can act on one case at the same time?"
    ask = Judgement(assessment="question_to_you", finished=True, reason="asks")
    actions = simulate(
        speak(0, question), until_ms=20_000, sim=Sim(judge=lambda _: ask, interims=interims)
    )
    replies = said(actions, "reply")
    assert len(replies) == 1
    final = speech_end(0, question)
    # The check runs after 1 s of silence, the judgement and the draft come back, and the reply
    # starts then, with no extra wait for silence.
    assert replies[0][0] - final <= 1000 + 1200 + 100


@INTERIMS
def test_a_finished_point_gets_a_reply_after_2_s_of_silence(interims: bool) -> None:
    actions = simulate(speak(0, POINT), until_ms=20_000, sim=Sim(interims=interims))
    replies = said(actions, "reply")
    assert len(replies) == 1
    silence_from = speech_end(0, POINT)
    assert replies[0][0] >= silence_from + policy.REPLY_SILENCE_MS
    assert replies[0][0] <= silence_from + policy.REPLY_SILENCE_MS + 1500


@INTERIMS
def test_an_unfinished_thought_gets_10_s_before_a_reply(interims: bool) -> None:
    half = "So the case has a status and then the events which"
    actions = simulate(
        speak(0, half),
        until_ms=30_000,
        sim=Sim(judge=lambda _: on_track(finished=False), interims=interims),
    )
    replies = said(actions, "reply")
    assert len(replies) == 1
    silence_from = speech_end(0, half)
    assert silence_from + 10_000 <= replies[0][0] <= silence_from + 11_500


@INTERIMS
def test_give_me_a_minute_means_90_s_of_quiet_then_take_your_time_once(interims: bool) -> None:
    wait = Judgement(assessment="wants_time", finished=True, reason="thinking")
    text = "Give me a minute to work out the numbers"
    actions = simulate(
        speak(0, text), until_ms=200_000, sim=Sim(judge=lambda _: wait, interims=interims)
    )
    lines = said(actions)
    assert [a.kind for _, a in lines] == ["take_your_time"]
    assert lines[0][0] >= speech_end(0, text) + policy.THINK_MS
    assert lines[0][1].log is True


@INTERIMS
def test_speaking_again_ends_the_quiet_time_without_take_your_time(interims: bool) -> None:
    wait = Judgement(assessment="wants_time", finished=True, reason="thinking")
    text = "Give me a minute to work out the numbers"

    def judge(newest: str) -> Judgement:
        return wait if newest.startswith("Give") else on_track()

    script = [*speak(0, text), *speak(30_000, POINT)]
    actions = simulate(script, until_ms=200_000, sim=Sim(judge=judge, interims=interims))
    assert [a.kind for _, a in said(actions)] == ["reply"]


def detour_talk(passages: int, gap: int = 22_000) -> list[tuple[int, Input]]:
    script: list[tuple[int, Input]] = []
    for n in range(passages):
        script += speak(n * gap, f"Now the segment size and retention and replication number {n}")
    return script


@INTERIMS
def test_a_detour_is_asked_about_after_3_checks_and_cut_in_on_after_6(interims: bool) -> None:
    actions = simulate(
        detour_talk(8),
        until_ms=200_000,
        sim=Sim(judge=lambda _: drift("detour"), interims=interims),
    )
    asks, cuts = said(actions, "ask"), said(actions, "cut_in")
    assert len(asks) == 1 and len(cuts) == 1
    checks = [at for at, _ in kinds(actions, Check)]
    assert asks[0][0] > checks[policy.DETOUR_ASK - 1]
    assert cuts[0][0] > checks[policy.DETOUR_CUT - 1] and cuts[0][0] < checks[policy.DETOUR_CUT]
    assert "refunds move real money" in asks[0][1].text
    assert cuts[0][1].text.startswith(policy.CUT_IN_LINE)
    assert not said(actions, "reply")  # a flagged passage gets no ordinary reply


@INTERIMS
def test_a_misread_is_asked_about_after_2_checks_and_cut_in_on_after_4(interims: bool) -> None:
    actions = simulate(
        detour_talk(6),
        until_ms=200_000,
        sim=Sim(judge=lambda _: drift("misread"), interims=interims),
    )
    checks = [at for at, _ in kinds(actions, Check)]
    asks, cuts = said(actions, "ask"), said(actions, "cut_in")
    assert len(asks) == 1 and len(cuts) == 1
    assert checks[policy.MISREAD_ASK - 1] < asks[0][0] < checks[policy.MISREAD_ASK]
    assert checks[policy.MISREAD_CUT - 1] < cuts[0][0] < checks[policy.MISREAD_CUT]


@INTERIMS
def test_two_clean_checks_end_an_episode_and_a_new_one_may_be_asked_about(interims: bool) -> None:
    pattern = ["misread"] * 2 + ["on_track"] * 2 + ["misread"] * 2
    script = detour_talk(len(pattern))
    answers = iter(pattern + ["on_track"] * 20)

    def judge(_: str) -> Judgement:
        kind = next(answers)
        return on_track() if kind == "on_track" else drift("misread")

    actions = simulate(script, until_ms=200_000, sim=Sim(judge=judge, interims=interims))
    assert len(said(actions, "ask")) == 2


def episodes(cycles: int) -> Callable[[str], Judgement]:
    """Episodes of four misread checks, each ended by two clean ones."""
    pattern = (["misread"] * 4 + ["on_track"] * 2) * cycles
    answers = iter(pattern + ["on_track"] * 1000)

    def judge(_: str) -> Judgement:
        kind = next(answers)
        return on_track() if kind == "on_track" else drift("misread")

    return judge


@INTERIMS
def test_cut_ins_are_limited_to_1_in_5_minutes(interims: bool) -> None:
    # An episode every 6 passages of 22 s is a cut-in due every 132 s.
    actions = simulate(
        detour_talk(30),
        until_ms=30 * 22_000,
        sim=Sim(judge=episodes(5), interims=interims),
    )
    cuts = [at for at, _ in said(actions, "cut_in")]
    assert len(cuts) >= 2
    assert all(b - a >= policy.CUT_WINDOW_MS for a, b in zip(cuts, cuts[1:], strict=False))


def test_cut_ins_are_limited_to_3_in_an_interview() -> None:
    actions = simulate(
        detour_talk(90),
        until_ms=90 * 22_000,
        sim=Sim(judge=episodes(15)),
    )
    assert len(said(actions, "cut_in")) == policy.CUTS_PER_INTERVIEW


@INTERIMS
def test_go_on_after_a_point_with_nothing_to_add_at_most_once_a_minute(interims: bool) -> None:
    script = [*speak(0, POINT), *speak(20_000, POINT), *speak(80_000, POINT)]
    actions = simulate(script, until_ms=120_000, sim=Sim(reply="", interims=interims))
    lines = said(actions)
    assert [a.kind for _, a in lines] == ["go_on", "go_on"]
    assert lines[1][0] - lines[0][0] >= policy.GO_ON_GAP_MS
    assert all(a.log is False for _, a in lines)


@INTERIMS
def test_talking_over_a_reply_stops_it_and_keeps_what_was_heard(interims: bool) -> None:
    actions = simulate(
        speak(0, POINT), until_ms=20_000, sim=Sim(talk_over={"reply": 800}, interims=interims)
    )
    commits = kinds(actions, CommitSaid)
    assert len(commits) == 1
    commit = commits[0][1]
    assert commit.played_ms == 800 and commit.done is False  # type: ignore[union-attr]


def test_talking_over_a_cut_in_is_ignored_for_its_first_3_s() -> None:
    # Drive a misread to a cut-in, and talk over it 1 s in.
    sim = Sim(judge=lambda _: drift("misread"), talk_over={"cut_in": 1000})
    actions_all = simulate(detour_talk(6), until_ms=200_000, sim=sim)
    cut = said(actions_all, "cut_in")[0]
    commits_after = [(at, a) for at, a in kinds(actions_all, CommitSaid) if at >= cut[0]]
    # The talk-over at 1 s was ignored: the cut-in is committed when its playback ends, whole.
    assert commits_after == [] or all(a.done for _, a in commits_after)  # type: ignore[union-attr]


@INTERIMS
def test_while_code_is_typed_there_is_no_go_on_and_no_detour_action(interims: bool) -> None:
    typing = [(t, CodeChanged()) for t in range(0, 200_000, 5_000)]
    script = [*detour_talk(8), *typing]
    actions = simulate(
        script,
        until_ms=200_000,
        sim=Sim(judge=lambda _: drift("detour"), reply="", interims=interims),
    )
    assert not said(actions, "ask") and not said(actions, "cut_in") and not said(actions, "go_on")


@INTERIMS
def test_a_misread_is_still_cut_in_on_while_code_is_typed(interims: bool) -> None:
    typing = [(t, CodeChanged()) for t in range(0, 200_000, 5_000)]
    actions = simulate(
        [*detour_talk(6), *typing],
        until_ms=200_000,
        sim=Sim(judge=lambda _: drift("misread"), interims=interims),
    )
    assert len(said(actions, "cut_in")) == 1


@INTERIMS
def test_the_interviewers_own_voice_heard_back_is_dropped(interims: bool) -> None:
    reply = "What would you do when two agents write at the same time?"
    script = [*speak(0, POINT)]
    # Speakers, not headphones: the reply is heard back while it plays.
    start = said(simulate(script, until_ms=20_000, sim=Sim(reply=reply)), "reply")[0][0]
    echo = [(start + 500, Heard(SpeechStarted())), (start + 2500, Heard(Final(reply)))]
    actions = simulate([*script, *echo], until_ms=30_000, sim=Sim(reply=reply, interims=interims))
    turns = [a.text for _, a in kinds(actions, RecordTurn)]  # type: ignore[union-attr]
    assert reply not in " ".join(turns)
    assert all(reply not in c.newest for _, c in kinds(actions, Check))  # type: ignore[union-attr]
    assert [a for _, a in kinds(actions, EchoDropped)] == [EchoDropped(len(reply.split()))]


@INTERIMS
def test_a_turn_is_written_when_the_interviewer_speaks_after_3_s_or_past_80_words(
    interims: bool,
) -> None:
    replied = simulate(speak(0, POINT), until_ms=20_000, sim=Sim(interims=interims))
    turn, reply = kinds(replied, RecordTurn)[0], said(replied, "reply")[0]
    assert turn[0] <= reply[0] and turn[1].text == POINT  # type: ignore[union-attr]
    quiet = simulate(
        speak(0, POINT),
        until_ms=20_000,
        sim=Sim(judge=lambda _: on_track(finished=False), interims=interims),
    )
    assert kinds(quiet, RecordTurn)[0][0] >= speech_end(0, POINT) + policy.TURN_SILENCE_MS - 100
    long = " ".join(f"w{i}" for i in range(90))
    split = simulate(
        speak(0, long + "."),
        until_ms=60_000,
        sim=Sim(judge=lambda _: on_track(False), interims=interims),
    )
    assert kinds(split, RecordTurn)[0][0] == speech_end(0, long + ".")


@INTERIMS
def test_resuming_while_a_reply_is_drafted_drops_the_draft_and_writes_nothing(
    interims: bool,
) -> None:
    script = [*speak(0, POINT), *speak(speech_end(0, POINT) + 1_500, "and one more thing")]
    actions = simulate(script, until_ms=14_000, sim=Sim(draft_ms=5_000, interims=interims))
    drops = kinds(actions, DropDraft)
    assert drops
    first_resume = speech_end(0, POINT) + 1_500
    assert not [at for at, _ in said(actions) if at < first_resume + 3_000]
    assert not [at for at, _ in kinds(actions, RecordTurn) if at < first_resume]


@INTERIMS
def test_the_session_ending_mid_sentence_writes_the_words_heard(interims: bool) -> None:
    half = speak(0, "I would put the refunds behind an idempotency key so that")[:-2]
    script = [*half, (5_000, Ending())]
    actions = simulate(script, until_ms=10_000, sim=Sim(interims=interims))
    turns = kinds(actions, RecordTurn)
    if interims:
        assert turns and turns[-1][1].text.startswith("I would put the refunds")  # type: ignore[union-attr]
    assert not [a for at, a in actions if at > 5_000]


def test_the_session_ending_while_the_interviewer_speaks_stops_it() -> None:
    actions = simulate(
        [*speak(0, POINT), (speech_end(0, POINT) + 3_300, Ending())],
        until_ms=30_000,
        sim=Sim(ms_per_char=500),
    )
    assert kinds(actions, Stop)


def test_five_minutes_before_the_end_it_says_so_once() -> None:
    actions = simulate([], until_ms=60_000, sim=Sim(ends_at_ms=30 * 60_000))
    assert [a.kind for _, a in said(actions)] == []
    actions = simulate([], until_ms=100_000, sim=Sim(ends_at_ms=80_000))
    lines = said(actions, "five_minutes")
    assert len(lines) == 1 and lines[0][1].text == policy.FIVE_MINUTES_LINE


def test_the_same_timeline_gives_the_same_actions_every_run() -> None:
    script = [*speak(0, POINT), *speak(30_000, LONG), *detour_talk(3)]
    first = simulate(script, until_ms=120_000)
    second = simulate(script, until_ms=120_000)
    assert first == second


def test_10000_inputs_take_under_1_s() -> None:
    state = initial(ends_at_ms=55 * 60_000)
    inputs: list[tuple[int, Input]] = []
    for n in range(2_500):
        at = n * 400
        inputs += [
            (at, Heard(SpeechStarted())),
            (at + 100, Heard(Interim(f"word {n}"))),
            (at + 200, Heard(Final(f"word {n}."))),
            (at + 300, Tick()),
        ]
    started = time.perf_counter()
    for at, item in inputs:
        state, _ = step(state, item, at)
    assert time.perf_counter() - started < 1.0


@INTERIMS
def test_an_announcement_waits_for_a_pause_and_is_said_once(interims: bool) -> None:
    offer = [(1_000, Announce(text="Would you like a hint?", kind="hint_offer"))]
    actions = simulate(
        [*speak(0, LONG), *offer], until_ms=80_000, sim=Sim(reply="", interims=interims)
    )
    offers = said(actions, "hint_offer")
    assert len(offers) == 1
    at, line = offers[0]
    assert line.text == "Would you like a hint?" and line.log
    # Never while they talk: only after a pause as long as the one before an ask.
    assert at >= speech_end(0, LONG) + policy.ASK_PAUSE_MS


def test_an_announcement_while_the_interviewer_speaks_waits_for_the_line_to_end() -> None:
    script = [
        *speak(0, POINT),
        (speech_end(0, POINT) + 3_000, Announce(text="Would you like a hint?", kind="hint_offer")),
    ]
    actions = simulate(script, until_ms=40_000, sim=Sim(reply="What would you check first?"))
    lines = said(actions)
    assert [s.kind for _, s in lines] == ["reply", "hint_offer"]
    reply_at, reply = lines[0]
    assert lines[1][0] >= reply_at + len(reply.text) * 60


NINETY = " ".join(f"word{i}" for i in range(90))


@INTERIMS
@pytest.mark.parametrize("text", [NINETY, LONG], ids=["90-words", "120-words"])
def test_a_long_point_already_checked_while_spoken_is_still_answered(
    interims: bool, text: str
) -> None:
    # Every word may be checked by the 45-word rule before the pause, so the pause has nothing
    # new to check. The reply must still be drafted and said.
    end = speech_end(0, text)
    actions = simulate(speak(0, text), until_ms=end + 15_000, sim=Sim(interims=interims))
    replies = said(actions, "reply")
    assert len(replies) == 1
    assert replies[0][0] >= end + policy.REPLY_SILENCE_MS


# -- a noise with no words after the candidate has spoken ------------------------------------------

QUESTION = "How many agents can act on one case at the same time?"
ASKS = Judgement(assessment="question_to_you", finished=True, reason="asks")


def heard(at: int, *events: SpeechEvent) -> list[tuple[int, Input]]:
    return [(at, Heard(event)) for event in events]


def noise(*starts: int, ms: int = 200) -> list[tuple[int, Input]]:
    """A sound at each of ``starts`` after the question's final, with no words in it."""
    final = speech_end(0, QUESTION)
    return [
        item
        for at in starts
        for item in (*heard(final + at, SpeechStarted()), *heard(final + at + ms, SpeechStopped()))
    ]


# With the simulator's times the check starts 1.0 s after the final, its judgement is back at
# 2.0 s and the draft at 2.2 s.
@INTERIMS
@pytest.mark.parametrize(
    ("starts", "sim"),
    [
        ((500,), Sim()),
        ((1_500,), Sim()),
        ((1_900,), Sim()),
        ((2_050,), Sim()),
        ((1_300,), Sim(judge_ms=2_000, draft_ms=200)),
        ((1_500, 2_100, 2_700, 5_000), Sim(draft_ms=5_000)),
    ],
    ids=[
        "before-the-check",
        "during-the-check",
        "across-the-judgement",
        "before-the-draft-is-ready",
        "after-the-draft-is-ready",
        "repeated",
    ],
)
def test_a_noise_with_no_words_does_not_lose_the_answer_to_a_question(
    interims: bool, starts: tuple[int, ...], sim: Sim
) -> None:
    actions = simulate(
        [*speak(0, QUESTION), *noise(*starts)],
        until_ms=60_000,
        sim=replace(sim, judge=lambda _: ASKS, interims=interims),
    )
    assert [a.kind for _, a in said(actions)] == ["reply"]
    # The noise costs no second model call, and the reply waits until words in it would be heard.
    assert len(kinds(actions, Draft)) == 1
    noise_ends = speech_end(0, QUESTION) + starts[-1] + 200
    assert said(actions)[0][0] >= noise_ends + policy.CHECK_AFTER_SILENCE_MS


@INTERIMS
@pytest.mark.parametrize("finished", [True, False], ids=["finished", "unfinished"])
def test_a_noise_with_no_words_only_restarts_the_silence_before_a_reply_to_a_point(
    interims: bool, finished: bool
) -> None:
    start = speech_end(0, POINT) + 1_900
    script = [*speak(0, POINT), *heard(start, SpeechStarted()), *heard(start, SpeechStopped())]
    actions = simulate(
        script, until_ms=60_000, sim=Sim(judge=lambda _: on_track(finished), interims=interims)
    )
    replies = said(actions)
    assert [a.kind for _, a in replies] == ["reply"]
    wait = policy.REPLY_SILENCE_MS if finished else policy.UNFINISHED_SILENCE_MS
    assert start + wait <= replies[0][0] <= start + wait + 1_000


@INTERIMS
def test_words_after_a_noise_replace_the_reply_and_only_one_is_said(interims: bool) -> None:
    more = "and how many cases are open at once"
    resumed = speech_end(0, QUESTION) + 2_300
    actions = simulate(
        [*speak(0, QUESTION), *noise(1_500), *speak(resumed, more)],
        until_ms=60_000,
        sim=Sim(judge=lambda _: ASKS, interims=interims),
    )
    assert [a.kind for _, a in said(actions)] == ["reply"]
    assert said(actions)[0][0] >= speech_end(resumed, more) + policy.CHECK_AFTER_SILENCE_MS
    first, second = (a for _, a in kinds(actions, Draft))
    assert isinstance(first, Draft) and isinstance(second, Draft)
    assert [a for _, a in kinds(actions, DropDraft)] == [DropDraft(first.draft)]
    assert second.words == f"{QUESTION} {more}"


@pytest.mark.parametrize("start", [1_500, 2_050])
@pytest.mark.parametrize("ending", [(), (Final(" "),)], ids=["no-final", "blank-final"])
def test_a_noise_first_heard_as_a_word_does_not_lose_the_answer(
    ending: tuple[SpeechEvent, ...], start: int
) -> None:
    at = speech_end(0, QUESTION) + start
    actions = simulate(
        [
            *speak(0, QUESTION),
            *heard(at, SpeechStarted(), Interim("um")),
            *heard(at + 200, *ending, SpeechStopped()),
        ],
        until_ms=60_000,
        sim=Sim(judge=lambda _: ASKS),
    )
    assert [a.kind for _, a in said(actions)] == ["reply"]


@pytest.mark.parametrize("start", [500, 1_500, 2_050])
def test_a_sound_that_never_stops_gives_the_floor_back_after_5_s_without_words(start: int) -> None:
    at = speech_end(0, QUESTION) + start
    actions = simulate(
        [*speak(0, QUESTION), *heard(at, SpeechStarted())],
        until_ms=60_000,
        sim=Sim(judge=lambda _: ASKS),
    )
    replies = said(actions)
    assert [a.kind for _, a in replies] == ["reply"]
    assert at + 5_000 <= replies[0][0] <= at + 5_000 + 1_500


def test_a_long_answer_is_not_taken_for_a_noise_when_the_engine_sends_no_interim_text() -> None:
    # Only the final tells such an engine's words from a noise, and it comes after they stop.
    resumed = speech_end(0, QUESTION) + 1_500
    actions = simulate(
        [*speak(0, QUESTION), *speak(resumed, LONG)],
        until_ms=speech_end(resumed, LONG) + 20_000,
        sim=Sim(judge=lambda _: ASKS, interims=False),
    )
    assert [a.kind for _, a in said(actions)] == ["reply"]
    assert said(actions)[0][0] > speech_end(resumed, LONG)


def test_a_request_for_time_is_not_answered_on_an_older_judgement() -> None:
    wait = Judgement(assessment="wants_time", finished=True, reason="thinking")
    later = " ".join(f"later{i}" for i in range(45))
    at = speech_end(0, POINT) + 2_100  # judged on track, and the reply not said yet
    actions = simulate(
        [*speak(0, POINT), *speak(at, later)],
        until_ms=speech_end(at, later) + policy.THINK_MS + 20_000,
        sim=Sim(judge=lambda newest: wait if "later" in newest else on_track()),
    )
    assert not said(actions, "reply")


# -- a sound with no words in the thinking time ----------------------------------------------------

MINUTE = "Give me a minute to work out the numbers"
# With the simulator's times the check starts 1.0 s after the final, and its judgement, which
# starts the thinking time, is back at 2.0 s.
ASKED = speech_end(0, MINUTE)
THINKING_ENDS = ASKED + 2_000 + policy.THINK_MS


def wants_time(newest: str) -> Judgement:
    if newest.startswith("Give"):
        return Judgement(assessment="wants_time", finished=True, reason="thinking")
    return on_track()


def cough(at: int, ms: int = 200) -> list[tuple[int, Input]]:
    return [*heard(at, SpeechStarted()), *heard(at + ms, SpeechStopped())]


@INTERIMS
@pytest.mark.parametrize(
    "coughs",
    [(ASKED + 1_900,), (30_000,), (10_000, 30_000, 60_000), (THINKING_ENDS - 100,)],
    ids=["as-it-is-judged", "once", "repeated", "as-the-time-runs-out"],
)
def test_a_cough_keeps_the_thinking_time_running(interims: bool, coughs: tuple[int, ...]) -> None:
    script = [
        *speak(0, MINUTE),
        *[item for at in coughs for item in cough(at)],
        (coughs[-1] + 1_000, Announce(text="Would you like a hint?", kind="hint_offer")),
    ]
    actions = simulate(script, until_ms=200_000, sim=Sim(judge=wants_time, interims=interims))
    lines = said(actions)
    assert [a.kind for _, a in lines] == ["take_your_time", "hint_offer"]
    assert THINKING_ENDS <= lines[0][0] <= THINKING_ENDS + 1_500


@INTERIMS
def test_words_after_a_cough_end_the_thinking_time(interims: bool) -> None:
    script = [*speak(0, MINUTE), *cough(10_000), *speak(30_000, POINT)]
    actions = simulate(script, until_ms=200_000, sim=Sim(judge=wants_time, interims=interims))
    lines = said(actions)
    assert [a.kind for _, a in lines] == ["reply"]
    assert lines[0][0] <= speech_end(30_000, POINT) + policy.REPLY_SILENCE_MS + 1_500


@INTERIMS
def test_an_answer_still_being_given_when_the_thinking_time_runs_out_is_not_spoken_over(
    interims: bool,
) -> None:
    # Without interim text its words come only with the final, 0.9 s after the sound stops.
    start = THINKING_ENDS - 2_000
    script = [*speak(0, MINUTE), *speak(start, POINT)]
    actions = simulate(script, until_ms=200_000, sim=Sim(judge=wants_time, interims=interims))
    assert [a.kind for _, a in said(actions)] == ["reply"]
    assert said(actions)[0][0] > speech_end(start, POINT)


def test_a_sound_that_never_stops_leaves_the_thinking_time_running() -> None:
    script = [
        *speak(0, MINUTE),
        *heard(30_000, SpeechStarted()),
        (40_000, Announce(text="Would you like a hint?", kind="hint_offer")),
    ]
    actions = simulate(script, until_ms=200_000, sim=Sim(judge=wants_time))
    lines = said(actions)
    assert [a.kind for _, a in lines] == ["take_your_time", "hint_offer"]
    assert THINKING_ENDS <= lines[0][0] <= THINKING_ENDS + 1_500


def test_a_candidate_who_talks_on_while_a_request_for_time_is_judged_is_answered() -> None:
    script = [*speak(0, MINUTE), *speak(ASKED + 1_100, POINT)]
    actions = simulate(script, until_ms=200_000, sim=Sim(judge=wants_time))
    assert [a.kind for _, a in said(actions)] == ["reply"]


@pytest.mark.parametrize("reported_ms", [800, 5_000], ids=["while-speaking", "after-the-sound"])
def test_time_asked_for_over_a_line_survives_a_cough(reported_ms: int) -> None:
    # The browser may report the talking over late, once the sound itself has stopped.
    sim = Sim(judge=wants_time, talk_over={"reply": reported_ms})
    line_at = said(simulate(speak(0, POINT), until_ms=20_000, sim=sim), "reply")[0][0]
    asked = speech_end(line_at + 500, MINUTE)
    script = [*speak(0, POINT), *speak(line_at + 500, MINUTE), *cough(asked + 30_000)]
    script.append((asked + 40_000, Announce(text="Would you like a hint?", kind="hint_offer")))
    lines = said(simulate(script, until_ms=200_000, sim=sim))
    assert [a.kind for _, a in lines] == ["reply", "take_your_time", "hint_offer"]
    assert lines[1][0] >= asked + policy.THINK_MS


def test_the_thinking_time_does_not_follow_the_candidate_to_the_next_question() -> None:
    script = [
        *speak(0, MINUTE),
        *heard(30_000, SpeechStarted()),
        (30_100, MovingOn()),
        *heard(30_200, SpeechStopped()),
        (31_000, Announce(text="Would you like a hint?", kind="hint_offer")),
    ]
    actions = simulate(script, until_ms=200_000, sim=Sim(judge=wants_time))
    assert [a.kind for _, a in said(actions)] == ["hint_offer"]
    assert said(actions)[0][0] <= 33_000
