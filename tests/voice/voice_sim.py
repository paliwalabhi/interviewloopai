"""A small simulator for the turn-taking core: scripted speech in, the listener, drafts and
playback answered by rules, and a tick every 100 ms. Same script, same actions, every run."""

import heapq
import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from interviewloop.voice.floor import (
    Action,
    Check,
    Draft,
    Heard,
    Input,
    PlaybackEnded,
    ReplyReady,
    Say,
    TalkedOver,
    Tick,
    initial,
    step,
)

from interviewloop.interviewer.listener import Judgement
from interviewloop.speech.base import Final, Interim, SpeechStarted, SpeechStopped

TICK_MS = 100
FINAL_LAG_MS = 900  # the final arrives about 0.9 s after speech stops
WORDS_PER_SECOND = 2.5


def on_track(finished: bool = True) -> Judgement:
    return Judgement(assessment="on_track", finished=finished, reason="fine")


def speak(at: int, text: str) -> list[tuple[int, Input]]:
    """A candidate saying ``text`` from ``at``: start, growing interims, stop, then the final."""
    words = text.split()
    ms_per_word = round(1000 / WORDS_PER_SECOND)
    out: list[tuple[int, Input]] = [(at, Heard(SpeechStarted()))]
    for n in range(1, len(words) + 1):
        out.append((at + n * ms_per_word, Heard(Interim(" ".join(words[:n])))))
    end = at + len(words) * ms_per_word
    out.append((end, Heard(SpeechStopped())))
    out.append((end + FINAL_LAG_MS, Heard(Final(text))))
    return out


def speech_end(at: int, text: str) -> int:
    return at + len(text.split()) * round(1000 / WORDS_PER_SECOND) + FINAL_LAG_MS


@dataclass
class Sim:
    judge: Callable[[str], Judgement] = lambda _: on_track()
    reply: str = "What would you do next?"
    judge_ms: int = 1000
    draft_ms: int = 1200
    ms_per_char: int = 60
    # Kind of line -> ms after it starts when the candidate talks over it.
    talk_over: dict[str, int] = field(default_factory=dict)
    interims: bool = True
    ends_at_ms: int = 55 * 60_000


def simulate(
    script: Sequence[tuple[int, Input]], until_ms: int, sim: Sim | None = None
) -> list[tuple[int, Action]]:
    sim = sim or Sim()
    order = itertools.count()
    queue: list[tuple[int, int, Input]] = []
    for at, item in script:
        if not sim.interims and isinstance(item, Heard) and isinstance(item.event, Interim):
            continue
        heapq.heappush(queue, (at, next(order), item))
    for at in range(0, until_ms + 1, TICK_MS):
        heapq.heappush(queue, (at, next(order), Tick()))
    state = initial(ends_at_ms=sim.ends_at_ms)
    seen: list[tuple[int, Action]] = []
    while queue:
        at, _, item = heapq.heappop(queue)
        if at > until_ms:
            break
        state, actions = step(state, item, at)
        for action in actions:
            seen.append((at, action))
            if isinstance(action, Check):
                verdict = sim.judge(action.newest)
                heapq.heappush(queue, (at + sim.judge_ms, next(order), _judged(action, verdict)))
            elif isinstance(action, Draft):
                ready = ReplyReady(draft=action.draft, text=sim.reply)
                heapq.heappush(queue, (at + sim.draft_ms, next(order), ready))
            elif isinstance(action, Say):
                if action.kind in sim.talk_over:
                    after = sim.talk_over[action.kind]
                    over = TalkedOver(utterance=action.utterance, played_ms=after)
                    heapq.heappush(queue, (at + after, next(order), over))
                else:
                    length = len(action.text) * sim.ms_per_char
                    done = PlaybackEnded(utterance=action.utterance, played_ms=length, done=True)
                    heapq.heappush(queue, (at + length, next(order), done))
    return seen


def _judged(check: Check, verdict: Judgement) -> Input:
    from interviewloop.voice.floor import Judged

    return Judged(check=check.check, judgement=verdict)


def kinds(actions: list[tuple[int, Action]], kind: type) -> list[tuple[int, Action]]:
    return [(at, a) for at, a in actions if isinstance(a, kind)]


def said(actions: list[tuple[int, Action]], kind: str | None = None) -> list[tuple[int, Say]]:
    return [(at, a) for at, a in actions if isinstance(a, Say) and (kind is None or a.kind == kind)]
