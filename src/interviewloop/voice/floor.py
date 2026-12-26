"""Who has the floor in a spoken interview, and what to do next. Pure: no I/O, no clock of its own.

`step(state, input, now_ms)` takes one thing that happened (speech heard, a tick, the listener's
judgement, a drafted reply, playback progress, a code change, the next question, the end) and
returns the new state and the actions to take. The conductor (V5) runs the actions and feeds the
results back as inputs. The same inputs at the same times always give the same actions. The rules
are in `policy.py`.

Interim text is optional: everything here also works with finals alone.
"""

from dataclasses import dataclass, replace
from typing import Literal

from interviewloop.interviewer.listener import Judgement
from interviewloop.speech.base import Final, Interim, SpeechEvent, SpeechStarted, SpeechStopped
from interviewloop.voice import policy

SayKind = Literal["reply", "go_on", "take_your_time", "ask", "cut_in", "five_minutes", "hint_offer"]


# -- inputs ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Heard:
    event: SpeechEvent


@dataclass(frozen=True)
class Tick:
    pass


@dataclass(frozen=True)
class Judged:
    check: int
    judgement: Judgement


@dataclass(frozen=True)
class ReplyReady:
    """A drafted reply. Empty text means the interviewer has nothing to add."""

    draft: int
    text: str


@dataclass(frozen=True)
class PlaybackEnded:
    utterance: int
    played_ms: int
    done: bool


@dataclass(frozen=True)
class TalkedOver:
    """The browser stopped playback because the candidate spoke over it."""

    utterance: int
    played_ms: int


@dataclass(frozen=True)
class CodeChanged:
    pass


@dataclass(frozen=True)
class MovingOn:
    """The candidate leaves this question for the next. The conversation goes on."""


@dataclass(frozen=True)
class Ending:
    """The session ends now, by the button or the clock."""


@dataclass(frozen=True)
class Announce:
    """A checked line the conductor wants said at the next pause, such as a hint offer."""

    text: str
    kind: SayKind


Input = (
    Heard
    | Tick
    | Judged
    | ReplyReady
    | PlaybackEnded
    | TalkedOver
    | CodeChanged
    | MovingOn
    | Ending
    | Announce
)


# -- actions -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class RecordTurn:
    """Write these words as one candidate turn, heard by speech."""

    text: str


@dataclass(frozen=True)
class Check:
    """Ask the listener about ``newest``, with the passages already checked before it."""

    check: int
    earlier: tuple[str, ...]
    newest: str


@dataclass(frozen=True)
class Draft:
    """Draft a reply to the words so far, which may not be written yet."""

    draft: int
    words: str


@dataclass(frozen=True)
class DropDraft:
    draft: int


@dataclass(frozen=True)
class Say:
    """Speak a line. ``log`` is false for a line that is never written, such as "Go on"."""

    utterance: int
    text: str
    kind: SayKind
    log: bool


@dataclass(frozen=True)
class Stop:
    utterance: int


@dataclass(frozen=True)
class CommitSaid:
    """Playback ended: write the line, cut to the ``played_ms`` the candidate heard."""

    utterance: int
    text: str
    kind: SayKind
    played_ms: int
    done: bool
    log: bool


@dataclass(frozen=True)
class EchoDropped:
    """A final of this many words was taken for the interviewer's own voice and left out."""

    words: int


Action = RecordTurn | Check | Draft | DropDraft | Say | Stop | CommitSaid | EchoDropped


# -- who has the floor -------------------------------------------------------------------------


@dataclass(frozen=True)
class Nobody:
    pass


@dataclass(frozen=True)
class CandidateSpeaking:
    """``think_until_ms``: a sound with no words so far, in time the candidate asked for."""

    think_until_ms: int | None = None


@dataclass(frozen=True)
class Thinking:
    """The candidate asked for time. Quiet until ``until_ms`` or until they speak.

    ``after_sound``: a sound came since, so words that arrive now are new and end it."""

    until_ms: int
    after_sound: bool = False


@dataclass(frozen=True)
class InterviewerSpeaking:
    utterance: Say
    started_ms: int


Floor = Nobody | CandidateSpeaking | Thinking | InterviewerSpeaking


@dataclass(frozen=True)
class FloorState:
    floor: Floor
    ends_at_ms: int
    next_id: int = 1
    # Finals not yet written as a turn, and their word count.
    pending: tuple[str, ...] = ()
    pending_words: int = 0
    interim: str = ""
    # The interim written when the last question was left. Its final repeats these words.
    carried: str = ""
    # Words not yet sent to the listener: finals, then the part of the interim already sent.
    unchecked: tuple[str, ...] = ()
    unchecked_words: int = 0
    interim_checked: int = 0
    checked: tuple[str, ...] = ()
    check: int | None = None
    # New words, or a reply dropped for words, wait for the next pause to be checked.
    check_due: bool = False
    last_heard_ms: int | None = None
    # The engine sends interim text, so a sound that goes on without any is not speech.
    sends_interims: bool = False
    # The judgement of every word heard so far, kept for a pause with nothing new to check.
    latest: Judgement | None = None
    # The judgement of the newest words, waiting for its reply, and the draft for it.
    verdict: Judgement | None = None
    draft: int | None = None
    draft_text: str | None = None
    ladder: policy.Ladder = policy.Ladder()
    ask_due: str | None = None
    announce_due: Announce | None = None
    cut_due: str | None = None
    cuts: tuple[int, ...] = ()
    last_go_on_ms: int | None = None
    last_code_ms: int | None = None
    echo_line: str = ""
    echo_until_ms: int = -1
    warned: bool = False
    ended: bool = False


def initial(ends_at_ms: int) -> FloorState:
    return FloorState(floor=Nobody(), ends_at_ms=ends_at_ms)


def step(state: FloorState, item: Input, now_ms: int) -> tuple[FloorState, list[Action]]:
    if state.ended:
        return state, []
    actions: list[Action] = []
    if isinstance(item, Ending):
        return _end(state, actions)
    if isinstance(item, MovingOn):
        return _move_on(state, now_ms, actions)
    if isinstance(item, Heard):
        state, event = _without_carried(state, item.event)
        state = _heard(state, event, now_ms, actions)
    elif isinstance(item, Judged):
        state = _judged(state, item, now_ms)
    elif isinstance(item, ReplyReady):
        if item.draft == state.draft:
            state = replace(state, draft_text=item.text)
    elif isinstance(item, PlaybackEnded):
        state = _played(state, item.utterance, item.played_ms, item.done, now_ms, actions)
    elif isinstance(item, TalkedOver):
        state = _talked_over(state, item, now_ms, actions)
    elif isinstance(item, CodeChanged):
        state = replace(state, last_code_ms=now_ms)
    elif isinstance(item, Announce):
        state = replace(state, announce_due=item)
    state = _act(state, now_ms, actions)
    return state, actions


# -- what was heard ----------------------------------------------------------------------------


def _echo(state: FloorState, text: str, now_ms: int) -> bool:
    playing = isinstance(state.floor, InterviewerSpeaking)
    if not playing and now_ms > state.echo_until_ms:
        return False
    line = state.floor.utterance.text if isinstance(state.floor, InterviewerSpeaking) else ""
    return policy.is_echo(text, line or state.echo_line)


def _without_carried(state: FloorState, event: SpeechEvent) -> tuple[FloorState, SpeechEvent]:
    """Leave out words already written with the last question. A passage that starts with other
    words is a new one and is kept whole."""
    if not state.carried or not isinstance(event, Interim | Final):
        return state, event
    words = event.text.split()
    count = policy.word_count(state.carried)
    if policy.is_echo(" ".join(words[:count]), state.carried):
        event = replace(event, text=" ".join(words[count:]))
        if isinstance(event, Interim):
            return state, event
    return replace(state, carried=""), event


def _sound(floor: Floor) -> Floor:
    """A sound began, and its words, if any, are not known yet."""
    if isinstance(floor, Thinking):
        return CandidateSpeaking(think_until_ms=floor.until_ms)
    return floor if isinstance(floor, CandidateSpeaking) else CandidateSpeaking()


def _sound_over(floor: Floor) -> Floor:
    """The sound ended. If it had no words, the time the candidate asked for goes on."""
    if not isinstance(floor, CandidateSpeaking):
        return floor
    if floor.think_until_ms is None:
        return Nobody()
    return Thinking(until_ms=floor.think_until_ms, after_sound=True)


def _words(floor: Floor) -> Floor:
    """The sound had words, so the time the candidate asked for is over."""
    if isinstance(floor, CandidateSpeaking):
        return CandidateSpeaking()
    return Nobody() if isinstance(floor, Thinking) and floor.after_sound else floor


def _heard(state: FloorState, event: SpeechEvent, now_ms: int, actions: list[Action]) -> FloorState:
    if isinstance(event, SpeechStarted):
        if isinstance(state.floor, InterviewerSpeaking):
            return state  # the browser decides whether this is talking over
        # It may be a noise, so a reply in the making is held, and dropped only for words. Time
        # the candidate asked for is kept in the same way.
        return replace(state, floor=_sound(state.floor), last_heard_ms=now_ms)
    if isinstance(event, SpeechStopped):
        return replace(state, floor=_sound_over(state.floor), last_heard_ms=now_ms)
    if isinstance(event, Interim):
        if _echo(state, event.text, now_ms):
            return state
        if state.draft is not None:
            # These words may never get a final, so the next pause is checked either way.
            state = replace(_resume(state, actions), check_due=True)
        state = replace(state, interim=event.text, last_heard_ms=now_ms, sends_interims=True)
        floor = _words(state.floor)
        if not isinstance(floor, InterviewerSpeaking | Thinking):
            floor = CandidateSpeaking()
        state = replace(state, floor=floor)
        return _check_if_long(state, now_ms, actions, drafted=False)
    if isinstance(event, Final):
        echo = _echo(state, event.text, now_ms)
        if echo:
            actions.append(EchoDropped(policy.word_count(event.text)))
        if echo or not event.text.strip():
            return replace(state, interim="", interim_checked=0)
        return _final(state, event.text, now_ms, actions)
    return state  # Closing: the speech adapter moves on by itself


def _resume(state: FloorState, actions: list[Action]) -> FloorState:
    """The candidate has said more: any reply in the making is thrown away."""
    if state.draft is not None:
        actions.append(DropDraft(state.draft))
    return replace(state, draft=None, draft_text=None, verdict=None)


def _final(state: FloorState, text: str, now_ms: int, actions: list[Action]) -> FloorState:
    words = text.split()
    new = words[state.interim_checked :]
    state = _resume(state, actions)
    state = replace(
        state,
        floor=_words(state.floor) if new else state.floor,
        pending=(*state.pending, text),
        pending_words=state.pending_words + len(words),
        unchecked=(*state.unchecked, " ".join(new)) if new else state.unchecked,
        unchecked_words=state.unchecked_words + len(new),
        interim="",
        interim_checked=0,
        last_heard_ms=now_ms,
        check_due=True,
        latest=state.latest if not new else None,
    )
    if state.pending_words > policy.TURN_MAX_WORDS:
        state = _record(state, actions)
    return _check_if_long(state, now_ms, actions, drafted=False)


def _check_if_long(
    state: FloorState, now_ms: int, actions: list[Action], *, drafted: bool
) -> FloorState:
    interim_new = state.interim.split()[state.interim_checked :]
    if state.check is not None:
        return state
    if state.unchecked_words + len(interim_new) < policy.CHECK_EVERY_WORDS:
        return state
    return _send_check(state, actions, interim_new, drafted=drafted)


def _send_check(
    state: FloorState, actions: list[Action], interim_new: list[str], *, drafted: bool
) -> FloorState:
    parts = [*state.unchecked, " ".join(interim_new)] if interim_new else list(state.unchecked)
    newest = " ".join(p for p in parts if p)
    if not newest:
        return state
    check_id = state.next_id
    actions.append(Check(check=check_id, earlier=state.checked, newest=newest))
    state = replace(
        state,
        next_id=check_id + 1,
        check=check_id,
        checked=(*state.checked, newest),
        unchecked=(),
        unchecked_words=0,
        interim_checked=state.interim_checked + len(interim_new),
        verdict=None,
    )
    if drafted:
        draft_id = state.next_id
        if state.draft is not None:
            actions.append(DropDraft(state.draft))
        actions.append(Draft(draft=draft_id, words=" ".join(state.pending)))
        state = replace(state, next_id=draft_id + 1, draft=draft_id, draft_text=None)
    return state


def _draft_on(state: FloorState, judgement: Judgement, actions: list[Action]) -> FloorState:
    draft_id = state.next_id
    if state.draft is not None:
        actions.append(DropDraft(state.draft))
    actions.append(Draft(draft=draft_id, words=" ".join(state.pending)))
    return replace(
        state,
        next_id=draft_id + 1,
        draft=draft_id,
        draft_text=None,
        verdict=judgement,
    )


def _record(state: FloorState, actions: list[Action]) -> FloorState:
    if state.pending:
        actions.append(RecordTurn(" ".join(state.pending)))
    return replace(state, pending=(), pending_words=0)


# -- the listener, playback and the end --------------------------------------------------------


def _typing(state: FloorState, now_ms: int) -> bool:
    return state.last_code_ms is not None and now_ms - state.last_code_ms < policy.TYPING_MS


def _judged(state: FloorState, item: Judged, now_ms: int) -> FloorState:
    if item.check != state.check:
        return state
    judgement = item.judgement
    # False when words came after the ones this judgement is about.
    heard_all = state.unchecked_words == 0 and policy.word_count(state.interim) <= (
        state.interim_checked
    )
    ladder, rung = policy.climb(state.ladder, judgement, _typing(state, now_ms))
    state = replace(state, check=None, ladder=ladder, latest=None)
    if rung.ask is not None:
        state = replace(state, ask_due=rung.ask)
    if rung.cut is not None:
        state = replace(state, ask_due=None)
        if policy.cut_allowed(state.cuts, now_ms):
            return replace(state, verdict=None, cut_due=rung.cut)
    if judgement.assessment == "wants_time":
        floor = state.floor
        until_ms = now_ms + policy.THINK_MS
        if isinstance(floor, CandidateSpeaking):
            if heard_all:
                floor = CandidateSpeaking(think_until_ms=until_ms)
        elif not isinstance(floor, InterviewerSpeaking):
            floor = Thinking(until_ms=until_ms)
        return replace(state, floor=floor, verdict=None)
    # Only a judgement of the newest words, made in a pause, leads to a reply.
    fresh = heard_all and state.draft is not None
    return replace(
        state, verdict=judgement if fresh else None, latest=judgement if heard_all else None
    )


def _played(
    state: FloorState,
    utterance: int,
    played_ms: int,
    done: bool,
    now_ms: int,
    actions: list[Action],
) -> FloorState:
    floor = state.floor
    if not (isinstance(floor, InterviewerSpeaking) and floor.utterance.utterance == utterance):
        return state
    line = floor.utterance
    actions.append(
        CommitSaid(
            utterance=utterance,
            text=line.text,
            kind=line.kind,
            played_ms=played_ms,
            done=done,
            log=line.log,
        )
    )
    return replace(
        state,
        floor=Nobody(),
        echo_line=line.text,
        echo_until_ms=now_ms + policy.ECHO_TAIL_MS,
        last_heard_ms=now_ms,
    )


def _talked_over(
    state: FloorState, item: TalkedOver, now_ms: int, actions: list[Action]
) -> FloorState:
    floor = state.floor
    if not (isinstance(floor, InterviewerSpeaking) and floor.utterance.utterance == item.utterance):
        return state
    if floor.utterance.kind == "cut_in" and item.played_ms < policy.CUT_IN_GRACE_MS:
        return state  # a cut-in holds the floor for its first 3 seconds
    state = _played(state, item.utterance, item.played_ms, False, now_ms, actions)
    return replace(state, floor=CandidateSpeaking())


def _settle(state: FloorState, actions: list[Action]) -> FloorState:
    """Stop the line playing, write every word heard, interim included, and drop the draft."""
    if isinstance(state.floor, InterviewerSpeaking):
        actions.append(Stop(state.floor.utterance.utterance))
    if state.interim:
        state = replace(
            state,
            pending=(*state.pending, state.interim),
            pending_words=state.pending_words + policy.word_count(state.interim),
        )
    state = _record(state, actions)
    if state.draft is not None:
        actions.append(DropDraft(state.draft))
    return replace(state, floor=Nobody(), draft=None, interim="")


def _end(state: FloorState, actions: list[Action]) -> tuple[FloorState, list[Action]]:
    return replace(_settle(state, actions), ended=True), actions


def _move_on(
    state: FloorState, now_ms: int, actions: list[Action]
) -> tuple[FloorState, list[Action]]:
    """Start the next question afresh. Only what belongs to the whole interview is kept."""
    _settle(state, actions)
    echo_line, echo_until_ms = state.echo_line, state.echo_until_ms
    if isinstance(state.floor, InterviewerSpeaking):
        echo_line = state.floor.utterance.text
        echo_until_ms = now_ms + policy.ECHO_TAIL_MS
    return FloorState(
        # A candidate mid-sentence still has the floor.
        floor=CandidateSpeaking() if isinstance(state.floor, CandidateSpeaking) else Nobody(),
        ends_at_ms=state.ends_at_ms,
        next_id=state.next_id,  # answers to the last question's checks and drafts match nothing
        carried=state.interim or state.carried,
        last_heard_ms=now_ms,
        sends_interims=state.sends_interims,
        cuts=state.cuts,
        last_go_on_ms=state.last_go_on_ms,
        echo_line=echo_line,
        echo_until_ms=echo_until_ms,
        warned=state.warned,
    ), actions


# -- deciding what to say ----------------------------------------------------------------------


def _give_floor_back(state: FloorState, now_ms: int) -> FloorState:
    """End a sound that never stopped, once no words have come for a while."""
    if not isinstance(state.floor, CandidateSpeaking) or not state.sends_interims:
        return state
    if state.last_heard_ms is None or now_ms - state.last_heard_ms < policy.NO_WORDS_MS:
        return state
    return replace(state, floor=_sound_over(state.floor))


def _silence(state: FloorState, now_ms: int) -> int | None:
    if not isinstance(state.floor, Nobody | Thinking):
        return None
    if state.last_heard_ms is None:
        return now_ms  # nothing heard yet: the whole session so far is quiet
    return now_ms - state.last_heard_ms


def _say(
    state: FloorState, text: str, kind: SayKind, log: bool, now_ms: int, actions: list[Action]
) -> FloorState:
    state = _record(state, actions)  # the interviewer takes the floor: write the words heard
    if state.draft is not None and kind != "reply":
        actions.append(DropDraft(state.draft))
    line = Say(utterance=state.next_id, text=text, kind=kind, log=log)
    actions.append(line)
    return replace(
        state,
        next_id=state.next_id + 1,
        floor=InterviewerSpeaking(utterance=line, started_ms=now_ms),
        verdict=None,
        draft=None,
        draft_text=None,
    )


def _act(state: FloorState, now_ms: int, actions: list[Action]) -> FloorState:
    if isinstance(state.floor, InterviewerSpeaking):
        return state
    if state.cut_due is not None:
        cut = state.cut_due
        state = replace(state, cut_due=None, cuts=(*state.cuts, now_ms), ask_due=None)
        return _say(state, f"{policy.CUT_IN_LINE} {cut}", "cut_in", True, now_ms, actions)
    state = _give_floor_back(state, now_ms)
    silence = _silence(state, now_ms)
    if silence is None:
        return state
    if not state.warned and state.ends_at_ms - now_ms <= policy.FIVE_MINUTES_MS:
        if silence >= policy.ASK_PAUSE_MS or state.last_heard_ms is None:
            state = replace(state, warned=True)
            return _say(state, policy.FIVE_MINUTES_LINE, "five_minutes", True, now_ms, actions)
    if isinstance(state.floor, Thinking):
        # After a sound, wait as long as before a check: its words may be on the way.
        if now_ms >= state.floor.until_ms and silence >= policy.CHECK_AFTER_SILENCE_MS:
            state = replace(state, floor=Nobody())
            return _say(state, policy.TAKE_YOUR_TIME_LINE, "take_your_time", True, now_ms, actions)
        return state
    if state.check_due and silence >= policy.CHECK_AFTER_SILENCE_MS:
        if state.check is None:
            interim_new = state.interim.split()[state.interim_checked :]
            state = replace(state, check_due=False)
            if state.unchecked or interim_new:
                state = _send_check(state, actions, interim_new, drafted=True)
            elif state.latest is not None:
                # Every word was judged while it was spoken: draft now, on that judgement.
                state = _draft_on(state, state.latest, actions)
    if state.pending and silence >= policy.TURN_SILENCE_MS:
        state = _record(state, actions)
    if state.ask_due is not None and silence >= policy.ASK_PAUSE_MS:
        ask = state.ask_due
        state = replace(state, ask_due=None)
        return _say(state, ask, "ask", True, now_ms, actions)
    if state.announce_due is not None and silence >= policy.ASK_PAUSE_MS:
        line = state.announce_due
        state = replace(state, announce_due=None)
        return _say(state, line.text, line.kind, True, now_ms, actions)
    return _reply(state, silence, now_ms, actions)


def _reply(state: FloorState, silence: int, now_ms: int, actions: list[Action]) -> FloorState:
    verdict = state.verdict
    if verdict is None or state.draft_text is None or state.check is not None:
        return state
    if verdict.assessment == "question_to_you":
        # Already over when the check began, unless a sound came since: its words may be on the way.
        wait = policy.CHECK_AFTER_SILENCE_MS
    elif verdict.assessment == "on_track":
        wait = policy.REPLY_SILENCE_MS if verdict.finished else policy.UNFINISHED_SILENCE_MS
    else:
        return replace(state, verdict=None)
    if silence < wait:
        return state
    if state.draft_text.strip():
        return _say(state, state.draft_text, "reply", True, now_ms, actions)
    gap_ok = state.last_go_on_ms is None or now_ms - state.last_go_on_ms >= policy.GO_ON_GAP_MS
    if gap_ok and not _typing(state, now_ms):
        state = replace(state, last_go_on_ms=now_ms)
        return _say(state, policy.GO_ON_LINE, "go_on", False, now_ms, actions)
    return replace(state, verdict=None, draft=None, draft_text=None)
