"""The turn-taking rules, in one place (docs/plans/phase-3.md, "Turn-taking rules").

They are starting values. Only the drift rows were tried, and only on made-up text.
"""

import re
from dataclasses import dataclass, replace

from interviewloop.interviewer.listener import Judgement
from interviewloop.session import state as session_state

# A redirect, asked or cut in, is written as a probe with this topic.
REDIRECT_TOPIC = session_state.REDIRECT_TOPIC

# The listener: after this many new words, and at each final followed by this much silence.
CHECK_EVERY_WORDS = 45
CHECK_AFTER_SILENCE_MS = 1_000
# Replies.
REPLY_SILENCE_MS = 2_000  # a finished point
UNFINISHED_SILENCE_MS = 10_000  # a thought that stopped partway
THINK_MS = 90_000  # "give me a minute"
ASK_PAUSE_MS = 1_000  # a redirect question waits for a pause this long
# A sound that has not stopped, with no words for this long, is a noise. In real speech the first
# words came within 0.9 s and an update every 0.44 s (docs/plans/phase-3.md).
NO_WORDS_MS = 5_000
# Drift: checks flagged in a row before asking, and before cutting in.
DETOUR_ASK = 3
DETOUR_CUT = 6
MISREAD_ASK = 2
MISREAD_CUT = 4
EPISODE_CLEAN = 2  # clean checks in a row that end an episode
CUT_WINDOW_MS = 300_000  # at most one cut-in in this window
CUTS_PER_INTERVIEW = 3
GO_ON_GAP_MS = 60_000
# The browser stops playback after this much speech over it, but not in a cut-in's first 3 s.
TALK_OVER_STOP_MS = 300
CUT_IN_GRACE_MS = 3_000
TYPING_MS = 10_000  # code changed this recently means the candidate is typing
# Echo: transcript that mostly repeats the line being played, or just played, is the interviewer.
ECHO_TAIL_MS = 500
ECHO_SHARE = 0.6
# A candidate turn is written after this much silence, or at the first final past this length.
TURN_SILENCE_MS = 3_000
TURN_MAX_WORDS = 80
FIVE_MINUTES_MS = 300_000

GO_ON_LINE = "Go on."
TAKE_YOUR_TIME_LINE = "Take your time."
CUT_IN_LINE = "Let me stop you there."
FIVE_MINUTES_LINE = "We have about five minutes left."

ASK_AFTER = {"detour": DETOUR_ASK, "misread": MISREAD_ASK}
CUT_AFTER = {"detour": DETOUR_CUT, "misread": MISREAD_CUT}

_WORD = re.compile(r"[a-z0-9']+")


def word_count(text: str) -> int:
    return len(text.split())


def is_echo(heard: str, line: str) -> bool:
    """Whether ``heard`` is mostly the interviewer's own ``line`` picked up by the microphone."""
    words = _WORD.findall(heard.lower())
    if not words or not line:
        return False
    spoken = set(_WORD.findall(line.lower()))
    return sum(1 for w in words if w in spoken) >= ECHO_SHARE * len(words)


@dataclass(frozen=True)
class Ladder:
    """Where an episode of drift stands. One ask and one cut-in per episode."""

    kind: str | None = None
    streak: int = 0
    clean: int = 0
    asked: bool = False
    cut: bool = False
    redirect: str | None = None


@dataclass(frozen=True)
class Rung:
    """What the latest check makes due: a question at the next pause, or a cut-in now."""

    ask: str | None = None
    cut: str | None = None


def climb(ladder: Ladder, judgement: Judgement, typing: bool) -> tuple[Ladder, Rung]:
    """Update the ladder with one check. A detour while the candidate types changes nothing."""
    kind = judgement.assessment if judgement.assessment in ASK_AFTER else None
    if kind == "detour" and typing:
        return ladder, Rung()
    if kind is None:
        clean = ladder.clean + 1
        if clean >= EPISODE_CLEAN:
            return Ladder(), Rung()
        return replace(ladder, clean=clean), Rung()
    streak = ladder.streak + 1 if kind == ladder.kind else 1
    redirect = judgement.redirect or ladder.redirect
    ladder = replace(ladder, kind=kind, streak=streak, clean=0, redirect=redirect)
    if redirect is None:
        return ladder, Rung()
    if not ladder.cut and streak >= CUT_AFTER[kind]:
        return replace(ladder, cut=True, asked=True), Rung(cut=redirect)
    if not ladder.asked and streak >= ASK_AFTER[kind]:
        return replace(ladder, asked=True), Rung(ask=redirect)
    return ladder, Rung()


def cut_allowed(cuts: tuple[int, ...], now_ms: int) -> bool:
    if len(cuts) >= CUTS_PER_INTERVIEW:
        return False
    return not cuts or now_ms - cuts[-1] >= CUT_WINDOW_MS
