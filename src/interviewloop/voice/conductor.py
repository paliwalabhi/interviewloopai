"""The conductor: one spoken interview over one WebSocket (docs/voice.md).

It feeds what happens (speech heard, playback, the listener's judgements, drafted replies, the
clock) into the pure turn-taking core in `floor.py`, and carries out the actions it returns. It
writes the log only through the session service. It speaks only text that has passed the leak
guard, hints word for word from the problem file, or the fixed lines in `policy.py`.

A reply is drafted with the candidate's words as a turn that is not written yet, and its parts
(a stage change, the reply, a hint) are written only when its playback ends, cut to what the
candidate heard. Nothing here logs what anyone said.
"""

import asyncio
import contextlib
import logging
import threading
from collections import deque
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import TypeVar

from pydantic import BaseModel, TypeAdapter, ValidationError
from starlette.websockets import WebSocket, WebSocketDisconnect

from interviewloop.api.models import (
    Caption,
    EventOut,
    FallbackOut,
    MuteIn,
    PlayedIn,
    SayOut,
    StateFrame,
    StateOut,
    StopOut,
    TalkedOverIn,
    UnmuteIn,
    VoiceIn,
    VoiceReady,
)
from interviewloop.content_format import Problem
from interviewloop.diagram import describe_scene
from interviewloop.events import (
    CodeSnapshot,
    Diagram,
    Event,
    Probe,
    SessionEnded,
    SessionId,
    Turn,
)
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.apply import apply_part
from interviewloop.interviewer.listener import ON_TRACK, Listener
from interviewloop.interviewer.numbers import StatedNumberExtractor, record_stated_numbers
from interviewloop.session import (
    HINT_OFFER_TEXT,
    REDIRECT_TOPIC,
    ActionRefused,
    SessionClosedError,
    SessionService,
    SessionState,
)
from interviewloop.speech.base import (
    INAUDIBLE,
    LISTEN_BYTES_PER_SECOND,
    SPEAK_BYTES_PER_SECOND,
    Final,
    Interim,
    SpeechError,
    SpeechEvent,
    SpeechStarted,
    SpeechStopped,
    SpeechToText,
    Transcription,
    Voice,
)
from interviewloop.voice import policy
from interviewloop.voice.floor import (
    Action,
    Announce,
    Check,
    CodeChanged,
    CommitSaid,
    Draft,
    DropDraft,
    Ending,
    FloorState,
    Heard,
    Input,
    Judged,
    Nobody,
    PlaybackEnded,
    RecordTurn,
    ReplyReady,
    Say,
    Stop,
    TalkedOver,
    Tick,
    initial,
    step,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

# The clock's end: the words heard are written this long before the session's planned end, so
# they land before the session service ends it.
END_AHEAD_MS = 1_000
# The end button: words already on their way through this server get this long to arrive.
END_SETTLE_S = 0.05
# Waiting for the conductor to write the last words before the session ends.
FLUSH_TIMEOUT_S = 5.0
# A line whose audio has not all arrived is taken to last this long per character.
CHARS_PER_SECOND = 14
FIXED_LINES = (
    policy.GO_ON_LINE,
    policy.TAKE_YOUR_TIME_LINE,
    policy.FIVE_MINUTES_LINE,
    HINT_OFFER_TEXT,
)
SPEECH_FAILED = "Speech stopped working, so type your answers instead."
# The waits before each new try after a lost connection. When they are used up, speech is off.
RECONNECT_DELAYS_S = (0.5, 1.0, 2.0)
# Audio kept while there is no connection. The oldest goes first.
HELD_BYTES = 10 * LISTEN_BYTES_PER_SECOND

_BROWSER: TypeAdapter[MuteIn | UnmuteIn | PlayedIn | TalkedOverIn] = TypeAdapter(VoiceIn)


class VoiceHub:
    """The conductor of each session with a voice socket open. One per session."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._live: dict[SessionId, Conductor] = {}

    def claim(self, sid: SessionId, conductor: "Conductor") -> bool:
        with self._lock:
            if sid in self._live:
                return False
            self._live[sid] = conductor
            return True

    def release(self, sid: SessionId, conductor: "Conductor") -> None:
        with self._lock:
            if self._live.get(sid) is conductor:
                del self._live[sid]

    async def flush(self, sid: SessionId) -> None:
        """Write the words heard and not yet written, and stop any line playing."""
        with self._lock:
            conductor = self._live.get(sid)
        if conductor is not None:
            await conductor.finish()


@dataclass(frozen=True)
class VoiceParts:
    """What a spoken interview is built from. Tests pass scripted speech."""

    speech: SpeechToText
    voice: Voice
    listener: Listener
    interviewer: iv.Interviewer
    # Origins allowed besides the server's own, such as a development server's.
    origins: tuple[str, ...] = ()
    tick_s: float = 0.25
    # How often, in quiet time, the interviewer is asked whether to offer a hint.
    nudge_every_ms: int = 30_000
    reconnect_delays: tuple[float, ...] = RECONNECT_DELAYS_S
    hub: VoiceHub = field(default_factory=VoiceHub)


@dataclass(frozen=True)
class _Audio:
    utterance: int
    chunks: AsyncGenerator[bytes]


@dataclass(frozen=True)
class _Line:
    say: Say
    parts: tuple[iv.ReplyPart, ...]


@dataclass(frozen=True)
class _Finish:
    done: "asyncio.Future[None]"


def heard_part(text: str, played_ms: int, audio_ms: int) -> str:
    """The words of ``text`` played in ``played_ms`` of ``audio_ms``. At least one once begun."""
    words = text.split()
    if played_ms <= 0 or not words:
        return ""
    if audio_ms <= 0 or played_ms >= audio_ms:
        return text
    count = max(1, int(len(words) * played_ms / audio_ms))
    return " ".join(words[:count])


def spoken_text(parts: tuple[iv.ReplyPart, ...], problem: Problem, hints_given: int) -> str:
    """What a drafted reply says aloud. A withheld reply says the fixed line."""
    texts: list[str] = []
    for part in parts:
        if isinstance(part, iv.Said):
            texts.append(part.text)
        elif isinstance(part, iv.Withheld):
            texts.append(iv.FALLBACK_LINE)
        elif isinstance(part, iv.GiveHint):
            texts.extend(h.text for h in problem.hints if h.level == hints_given + 1)
    return " ".join(t.strip() for t in texts if t.strip())


def latest_work(events: list[Event]) -> tuple[str | None, str | None]:
    """The newest code and the newest drawing, as the listener is shown them."""
    code: str | None = None
    drawing: str | None = None
    for item in events:
        if isinstance(item.event, CodeSnapshot):
            code = item.event.code
        elif isinstance(item.event, Diagram):
            drawing = describe_scene(item.event.scene)
    return code, drawing


def rebuild(events: list[Event], ends_at_ms: int) -> FloorState:
    """Where turn-taking stands after a reconnect, from what the log holds."""
    said = [
        e.event.text
        for e in events
        if isinstance(e.event, Turn) and e.event.speaker == "interviewer"
    ]
    cuts = tuple(
        e.event.at_ms
        for e in events
        if isinstance(e.event, Probe)
        and e.event.topic == REDIRECT_TOPIC
        and e.event.text.startswith(policy.CUT_IN_LINE)
    )
    # A warning cut short still counts as given.
    warned = any(policy.FIVE_MINUTES_LINE.startswith(text) for text in said)
    return replace(initial(ends_at_ms), cuts=cuts, warned=warned)


class Conductor:
    def __init__(
        self,
        service: SessionService,
        problem: Problem,
        sid: SessionId,
        parts: VoiceParts,
        numbers: StatedNumberExtractor | None = None,
    ) -> None:
        self._service = service
        self._problem = problem
        self._sid = sid
        self._parts = parts
        self._numbers = numbers
        self._loop: asyncio.AbstractEventLoop | None = None
        self._inputs: asyncio.Queue[Input | _Finish] = asyncio.Queue()
        self._outbox: asyncio.Queue[str | _Audio] = asyncio.Queue()
        self._floor = initial(0)
        self._last_seq = 0
        self._last_nudge_ms = 0
        self._nudging: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._drafting: dict[int, asyncio.Task[None]] = {}
        self._drafts: dict[int, tuple[iv.ReplyPart, ...]] = {}
        self._lines: dict[int, _Line] = {}
        self._stopped: set[int] = set()
        self._audio_bytes: dict[int, int] = {}
        self._audio_done: set[int] = set()
        self._fixed: dict[str, bytes] = {}
        self._voice_lock = asyncio.Lock()
        self._transcription: Transcription | None = None
        self._listening: asyncio.Task[None] | None = None
        self._muted = False
        # Speech has worked once, so losing it is worth another try.
        self._opened = False
        # Lost connections in a row, with nothing heard between them.
        self._drops = 0
        # Audio waiting for a new connection, or None while no reconnect is under way.
        self._held: deque[bytes] | None = None
        # The words of the passage in progress that have no final yet.
        self._interim = ""
        self._speaking = False

    # -- the socket ----------------------------------------------------------------------------

    async def run(self, ws: WebSocket) -> None:
        """Serve the socket until the browser leaves."""
        self._loop = asyncio.get_running_loop()
        events = await self._call(self._service.events, self._sid)
        state = await self._call(self._service.state, self._sid)
        now = await self._call(self._service.elapsed_ms, self._sid)
        self._last_seq = events[-1].seq if events else 0
        self._last_nudge_ms = now
        self._floor = rebuild(events, _ends_at(state))
        workers = [
            asyncio.create_task(self._send_all(ws)),
            asyncio.create_task(self._run_floor()),
            asyncio.create_task(self._ticks()),
            asyncio.create_task(self._prepare_fixed_lines()),
        ]
        self._listen()
        try:
            await self._receive_all(ws)
            # The browser has gone. What it reported before leaving is still carried out, and
            # the words heard are written, so a reconnect loses nothing that was said.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._finish_here(), FLUSH_TIMEOUT_S)
        finally:
            nudging = [self._nudging] if self._nudging is not None else []
            for task in [*workers, *self._tasks, *self._drafting.values(), *nudging]:
                task.cancel()
            if self._listening is not None:
                self._listening.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.gather(*workers, return_exceptions=True)

    async def _receive_all(self, ws: WebSocket) -> None:
        while True:
            try:
                message = await ws.receive()
            except WebSocketDisconnect:
                return
            if message["type"] == "websocket.disconnect":
                return
            data = message.get("bytes")
            if data is not None:
                if not self._muted:
                    await self._send_audio(data)
                continue
            text = message.get("text")
            if text is not None:
                await self._browser_frame(text)

    async def _browser_frame(self, text: str) -> None:
        try:
            frame = _BROWSER.validate_json(text)
        except ValidationError:
            logger.info("voice frame refused session_id=%s", self._sid)
            return
        if isinstance(frame, MuteIn):
            self._muted = True
            logger.info("voice muted session_id=%s", self._sid)
            self._held = None
            self._interim, self._speaking = "", False
            if self._listening is not None:
                self._listening.cancel()
        elif isinstance(frame, PlayedIn):
            await self._inputs.put(PlaybackEnded(frame.utterance_id, frame.ms, frame.done))
        elif isinstance(frame, TalkedOverIn):
            logger.info(
                "voice talked over session_id=%s utterance=%d heard_ms=%d level=%s",
                self._sid,
                frame.utterance_id,
                frame.ms,
                "unknown" if frame.level is None else f"{frame.level:.4f}",
            )
            await self._inputs.put(TalkedOver(frame.utterance_id, frame.ms))
        elif isinstance(frame, UnmuteIn) and self._muted:
            self._muted = False
            logger.info("voice unmuted session_id=%s", self._sid)
            self._listen()

    def _send(self, frame: BaseModel) -> None:
        self._outbox.put_nowait(frame.model_dump_json())

    async def _send_all(self, ws: WebSocket) -> None:
        while True:
            item = await self._outbox.get()
            if isinstance(item, str):
                await ws.send_text(item)
            else:
                await self._play(ws, item)

    async def _play(self, ws: WebSocket, audio: _Audio) -> None:
        sent = 0
        try:
            async with self._voice_lock, contextlib.aclosing(audio.chunks) as chunks:
                async for chunk in chunks:
                    if audio.utterance in self._stopped:
                        return
                    sent += len(chunk)
                    self._audio_bytes[audio.utterance] = sent
                    await ws.send_bytes(chunk)
            self._audio_done.add(audio.utterance)
        except SpeechError as exc:
            # The text was shown with the say frame, so the line counts as said.
            logger.warning("voice failed session_id=%s error=%s", self._sid, type(exc).__name__)
            self._audio_done.add(audio.utterance)
            line = self._lines.get(audio.utterance)
            length = 0 if line is None else len(line.say.text) * 1000 // CHARS_PER_SECOND
            await self._inputs.put(PlaybackEnded(audio.utterance, length, True))

    # -- listening -----------------------------------------------------------------------------

    async def _send_audio(self, data: bytes) -> None:
        if self._transcription is None:
            self._hold(data)
            return
        try:
            await self._transcription.send(data)
        except SpeechError as exc:
            # The reader may not have noticed, so it is stopped and the loss handled here.
            if self._listening is not None:
                self._listening.cancel()
            self._transcription = None
            self._held = deque([data])
            self._listening = asyncio.create_task(self._hear(lost=exc))

    def _hold(self, data: bytes) -> None:
        if self._held is not None:
            self._held.append(data)
            while sum(map(len, self._held)) > HELD_BYTES and len(self._held) > 1:
                self._held.popleft()

    def _listen(self) -> None:
        if self._listening is None or self._listening.done():
            self._listening = asyncio.create_task(self._hear())

    async def _hear(self, lost: SpeechError | None = None) -> None:
        """Listen until muted or gone, opening a new connection when one is lost."""
        while True:
            if lost is not None and not await self._wait_to_reconnect(lost):
                return
            try:
                await self._listen_once()
                return
            except SpeechError as exc:
                lost = exc
                self._transcription = None

    async def _listen_once(self) -> None:
        async with self._parts.speech.open(list(self._problem.vocabulary)) as transcription:
            # Audio still arriving is held behind what is held already, so the order is kept.
            while self._held:
                await transcription.send(self._held[0])
                self._held.popleft()
            self._held = None
            self._opened = True
            self._transcription = transcription
            self._send(VoiceReady())
            async for event in transcription.events():
                self._drops = 0
                await self._heard(event)
            self._transcription = None

    async def _heard(self, event: SpeechEvent) -> None:
        if isinstance(event, Interim):
            self._interim = event.text
            self._send(Caption(text=event.text, final=False))
        elif isinstance(event, Final):
            self._interim = ""
            self._send(Caption(text=event.text, final=True))
        elif isinstance(event, SpeechStarted):
            self._speaking = True
        elif isinstance(event, SpeechStopped):
            self._speaking = False
        await self._inputs.put(Heard(event))

    async def _wait_to_reconnect(self, exc: SpeechError) -> bool:
        """Keep the words half heard, then wait. False when speech is off."""
        delays = self._parts.reconnect_delays
        if not self._opened or self._drops >= len(delays):
            self._speech_failed(exc)
            return False
        if self._held is None:
            self._held = deque()
        logger.warning(
            "speech lost session_id=%s error=%s try=%d",
            self._sid,
            type(exc).__name__,
            self._drops + 1,
        )
        if self._interim:
            await self._heard(Final(f"{self._interim} {INAUDIBLE}"))
        if self._speaking:
            await self._heard(SpeechStopped())
        await asyncio.sleep(delays[self._drops])
        self._drops += 1
        return True

    def _speech_failed(self, exc: SpeechError) -> None:
        logger.warning("speech off session_id=%s error=%s", self._sid, type(exc).__name__)
        self._transcription = None
        self._held = None
        self._send(FallbackOut(reason=SPEECH_FAILED))

    # -- the floor -----------------------------------------------------------------------------

    async def _ticks(self) -> None:
        while True:
            await asyncio.sleep(self._parts.tick_s)
            await self._inputs.put(Tick())

    async def finish(self) -> None:
        """Called from any thread's loop: end the floor, writing what was heard. Returns once
        written."""
        loop = self._loop
        if loop is None:
            return
        if asyncio.get_running_loop() is loop:
            await asyncio.wait_for(self._finish_here(), FLUSH_TIMEOUT_S)
            return
        future = asyncio.run_coroutine_threadsafe(self._finish_here(), loop)
        try:
            await asyncio.wait_for(asyncio.wrap_future(future), FLUSH_TIMEOUT_S)
        except TimeoutError:
            future.cancel()
            logger.warning("voice flush timed out session_id=%s", self._sid)

    async def _finish_here(self) -> None:
        await asyncio.sleep(END_SETTLE_S)
        done: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        await self._inputs.put(_Finish(done))
        await done

    async def _run_floor(self) -> None:
        while True:
            item = await self._inputs.get()
            if isinstance(item, _Finish):
                try:
                    await self._handle(Ending())
                finally:
                    if not item.done.done():
                        item.done.set_result(None)
                continue
            try:
                await self._handle(item)
            except Exception as exc:  # one bad step must not end the interview
                logger.error(
                    "voice step failed session_id=%s type=%s", self._sid, type(exc).__name__
                )

    async def _handle(self, item: Input) -> None:
        now = await self._call(self._service.elapsed_ms, self._sid)
        if isinstance(item, Tick) and not self._floor.ended:
            if now >= self._floor.ends_at_ms - END_AHEAD_MS:
                item = Ending()
            else:
                self._maybe_nudge(now)
        draft_before = self._floor.draft
        self._floor, actions = step(self._floor, item, now)
        for action in actions:
            await self._do(action, draft_before)
        await self._publish()

    async def _do(self, action: Action, draft_before: int | None) -> None:
        if isinstance(action, RecordTurn):
            await self._record(action.text)
        elif isinstance(action, Check):
            self._spawn(self._check(action))
        elif isinstance(action, Draft):
            self._drafting[action.draft] = asyncio.create_task(self._draft(action))
        elif isinstance(action, DropDraft):
            task = self._drafting.pop(action.draft, None)
            if task is not None:
                task.cancel()
            self._drafts.pop(action.draft, None)
        elif isinstance(action, Say):
            parts: tuple[iv.ReplyPart, ...] = ()
            if action.kind == "reply" and draft_before is not None:
                parts = self._drafts.pop(draft_before, ())
                self._drafting.pop(draft_before, None)
            self._lines[action.utterance] = _Line(action, parts)
            self._send(SayOut(utterance_id=action.utterance, text=action.text, kind=action.kind))
            self._outbox.put_nowait(_Audio(action.utterance, self._audio_of(action.text)))
        elif isinstance(action, Stop):
            self._stopped.add(action.utterance)
            self._lines.pop(action.utterance, None)
            self._send(StopOut(utterance_id=action.utterance))
        elif isinstance(action, CommitSaid):
            await self._commit(action)

    async def _audio_of(self, text: str) -> AsyncGenerator[bytes]:
        cached = self._fixed.get(text)
        if cached is not None:
            step_bytes = SPEAK_BYTES_PER_SECOND // 10
            for start in range(0, len(cached), step_bytes):
                yield cached[start : start + step_bytes]
            return
        async for chunk in self._parts.voice.speak(text):
            yield chunk

    async def _prepare_fixed_lines(self) -> None:
        """Speak the fixed lines once, so they play from memory with no wait."""
        for line in FIXED_LINES:
            try:
                async with self._voice_lock:
                    audio = b"".join([c async for c in self._parts.voice.speak(line)])
            except SpeechError as exc:
                logger.warning(
                    "fixed line not prepared session_id=%s error=%s", self._sid, type(exc).__name__
                )
                return
            self._fixed[line] = audio

    # -- what the actions do -------------------------------------------------------------------

    async def _record(self, text: str) -> None:
        try:
            await self._call(self._service.candidate_turn, self._sid, text, "speech")
        except (ActionRefused, SessionClosedError) as exc:
            logger.info(
                "spoken turn not written session_id=%s reason=%s", self._sid, type(exc).__name__
            )
            return
        if self._numbers is not None:
            self._spawn(self._stated_numbers(self._numbers, text))

    async def _stated_numbers(self, extractor: StatedNumberExtractor, text: str) -> None:
        await record_stated_numbers(self._service, extractor, self._sid, self._problem, text)

    async def _check(self, check: Check) -> None:
        events = await self._call(self._service.events, self._sid)
        code, drawing = latest_work(events)
        try:
            judgement = await self._parts.listener.judge(
                self._problem, check.earlier, check.newest, code=code, drawing=drawing
            )
        except Exception as exc:
            logger.error("listener failed session_id=%s type=%s", self._sid, type(exc).__name__)
            judgement = ON_TRACK
        await self._inputs.put(Judged(check.check, judgement))

    async def _context(self, events: list[Event]) -> iv.TurnContext:
        state = await self._call(self._service.state, self._sid)
        now = await self._call(self._service.elapsed_ms, self._sid)
        return iv.TurnContext(
            session_id=self._sid,
            problem=self._problem,
            events=events,
            state=state,
            mode="checked",
            elapsed_ms=now,
            spoken=True,
        )

    async def _draft(self, draft: Draft) -> None:
        text = ""
        try:
            events = await self._call(self._service.events, self._sid)
            now = await self._call(self._service.elapsed_ms, self._sid)
            if draft.words.strip():
                turn = Turn(at_ms=now, speaker="candidate", text=draft.words, source="speech")
                events = [*events, Event(seq=(events[-1].seq if events else 0) + 1, event=turn)]
            last = events[-1].event if events else None
            if isinstance(last, Turn) and last.speaker == "candidate":
                ctx = await self._context(events)
                parts = tuple(
                    [
                        p
                        async for p in self._parts.interviewer.reply(ctx)
                        if not isinstance(p, iv.Delta)
                    ]
                )
                self._drafts[draft.draft] = parts
                text = spoken_text(parts, self._problem, ctx.state.hints_given)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("draft failed session_id=%s type=%s", self._sid, type(exc).__name__)
        await self._inputs.put(ReplyReady(draft.draft, text))

    def _maybe_nudge(self, now: int) -> None:
        quiet = isinstance(self._floor.floor, Nobody) and self._floor.announce_due is None
        busy = self._nudging is not None and not self._nudging.done()
        if quiet and not busy and now - self._last_nudge_ms >= self._parts.nudge_every_ms:
            self._last_nudge_ms = now
            self._nudging = asyncio.create_task(self._nudge())

    async def _nudge(self) -> None:
        try:
            state = await self._call(self._service.state, self._sid)
            if state.ended or state.hint_offer_open:
                return
            ctx = await self._context(await self._call(self._service.events, self._sid))
            async for part in self._parts.interviewer.nudge(ctx):
                if isinstance(part, iv.OfferHint):
                    await self._inputs.put(Announce(HINT_OFFER_TEXT, "hint_offer"))
                    return
        except Exception as exc:
            logger.error("nudge failed session_id=%s type=%s", self._sid, type(exc).__name__)

    def _audio_ms(self, utterance: int, text: str) -> int:
        if utterance in self._audio_done:
            return self._audio_bytes.get(utterance, 0) * 1000 // SPEAK_BYTES_PER_SECOND
        return len(text) * 1000 // CHARS_PER_SECOND

    def _log_line_end(self, said: CommitSaid, audio_ms: int, heard: str) -> None:
        """Why a line stopped. ``audio_gap``: the browser ran out of audio before all was sent."""
        sent = said.utterance in self._audio_done
        reason = "talked_over" if not said.done else "played" if sent else "audio_gap"
        logger.log(
            logging.WARNING if reason == "audio_gap" else logging.INFO,
            "voice line ended session_id=%s utterance=%d kind=%s reason=%s played_ms=%d "
            "audio_ms=%d audio_complete=%s words=%d kept=%d",
            self._sid,
            said.utterance,
            said.kind,
            reason,
            said.played_ms,
            audio_ms,
            sent,
            len(said.text.split()),
            len(heard.split()),
        )

    async def _commit(self, said: CommitSaid) -> None:
        line = self._lines.pop(said.utterance, None)
        audio_ms = self._audio_ms(said.utterance, said.text)
        heard = said.text if said.done else heard_part(said.text, said.played_ms, audio_ms)
        self._log_line_end(said, audio_ms, heard)
        try:
            if said.kind == "reply":
                parts = line.parts if line is not None and line.parts else (iv.Said(said.text),)
                for part in parts:
                    if isinstance(part, iv.Said | iv.Withheld):
                        if heard:
                            await self._call(self._service.interviewer_turn, self._sid, heard)
                    elif not isinstance(part, iv.Delta):
                        await self._call(apply_part, self._service, self._sid, part)
            elif said.kind in ("ask", "cut_in"):
                if heard:
                    await self._call(self._service.redirect, self._sid, heard)
            elif said.kind == "hint_offer":
                if heard:
                    await self._call(self._service.offer_hint, self._sid)
            elif said.log and heard:
                await self._call(self._service.interviewer_turn, self._sid, heard)
        except (ActionRefused, SessionClosedError) as exc:
            logger.info(
                "spoken line not written session_id=%s reason=%s", self._sid, type(exc).__name__
            )

    async def _publish(self) -> None:
        """Send the events written since the last look, by anyone, then the state."""
        events = await self._call(self._service.events, self._sid, self._last_seq)
        if not events:
            return
        self._last_seq = events[-1].seq
        for item in events:
            self._send(EventOut(event=item))
            if isinstance(item.event, CodeSnapshot):
                self._inputs.put_nowait(CodeChanged())
            elif isinstance(item.event, SessionEnded) and not self._floor.ended:
                self._inputs.put_nowait(Ending())
        if all(_candidate_turn(item) for item in events):
            return  # as in the reply stream, the candidate's own turn comes with no state
        state = await self._call(self._service.state, self._sid)
        now = await self._call(self._service.elapsed_ms, self._sid)
        self._floor = replace(self._floor, ends_at_ms=_ends_at(state))
        self._send(StateFrame(state=StateOut.of(state, now)))

    # -- helpers -------------------------------------------------------------------------------

    def _spawn(self, work: Awaitable[None]) -> None:
        async def run() -> None:
            try:
                await work
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error(
                    "voice task failed session_id=%s type=%s", self._sid, type(exc).__name__
                )

        task = asyncio.create_task(run())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _call(self, fn: Callable[..., T], *args: object) -> T:
        return await asyncio.to_thread(fn, *args)


def _candidate_turn(item: Event) -> bool:
    return isinstance(item.event, Turn) and item.event.speaker == "candidate"


def _ends_at(state: SessionState) -> int:
    return state.session_ends_ms if state.session_ends_ms is not None else 2**62
