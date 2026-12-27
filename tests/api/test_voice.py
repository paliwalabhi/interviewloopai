"""The voice socket: a spoken interview held over one WebSocket, with scripted speech."""

import asyncio
import logging
import sqlite3
import threading
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from api_helpers import FOLDERS, PROBLEMS, ROLES, START_MS
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from interviewloop.api.parts import AppParts
from interviewloop.content_format import load_candidate_files, roles_by_problem
from interviewloop.events import Event as Stored
from interviewloop.events import (
    EventStore,
    Hint,
    PhaseEntered,
    Probe,
    QuestionStarted,
    SessionId,
    Turn,
    TurnSource,
)
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.listener import Listener
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.interviewer.scripted import ScriptedInterviewer
from interviewloop.interviewer.types import (
    FALLBACK_LINE,
    EnterStage,
    GiveHint,
    Interviewer,
    OfferHint,
    ReplyPart,
    Said,
    TurnContext,
)
from interviewloop.main import create_app
from interviewloop.models.base import Completion, ModelRequest, ProviderServerError, T, Usage
from interviewloop.models.spend import PriceTable, SpendGuard, SpendLedger
from interviewloop.session import (
    HINT_OFFER_TEXT,
    ActionRefused,
    FakeClock,
    HintTiming,
    SessionClosedError,
    SessionService,
    state_from_events,
)
from interviewloop.speech.base import (
    SPEAK_BYTES_PER_SECOND,
    Final,
    Interim,
    SpeechEvent,
    SpeechStarted,
    SpeechStopped,
    SpeechToText,
    SpeechUnavailable,
    Voice,
)
from interviewloop.speech.fake import ScriptedVoice, TextInSpeechToText, TextInTranscription
from interviewloop.speech.gemini import GeminiSpeechToText, GeminiVoice
from interviewloop.speech.meter import SpeechMeter, speech_price
from interviewloop.voice import policy
from interviewloop.voice.conductor import (
    HELD_BYTES,
    RECONNECT_DELAYS_S,
    Conductor,
    VoiceHub,
    VoiceParts,
)
from interviewloop.voice.floor import Input, Tick

ORIGIN = {"origin": "http://127.0.0.1"}
GUARDS = {p: LeakGuard.from_folder(f) for p, f in FOLDERS.items()}
TIMING = HintTiming(stuck_after_ms=180_000, offer_after_ms=360_000)


class Judge:
    """Answers the listener from a list, then on_track and finished."""

    spec = "fake:listener"

    def __init__(self, verdicts: Sequence[dict[str, object]] = ()) -> None:
        self.verdicts = list(verdicts)

    async def stream_text(self, request: ModelRequest) -> Any:
        raise AssertionError("the listener never streams")
        yield ""  # pragma: no cover

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        answer = (
            self.verdicts.pop(0)
            if self.verdicts
            else {"assessment": "on_track", "finished": True, "reason": "ok", "redirect": ""}
        )
        return Completion(
            value=schema.model_validate(answer),
            usage=Usage(input_tokens=1, output_tokens=1),
            model="f",
        )


class Leaky:
    """An interviewer model that reads out the first hint, which the leak guard must stop."""

    spec = "fake:leaky"

    async def stream_text(self, request: ModelRequest) -> Any:
        yield PROBLEMS["shared-case"].hints[0].text

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        fields = schema.model_fields
        answer: dict[str, object] = {"stage": ""} if "stage" in fields else {"give_hint": False}
        return Completion(
            value=schema.model_validate(answer),
            usage=Usage(input_tokens=1, output_tokens=1),
            model="f",
        )


class VoiceRig:
    def __init__(
        self,
        tmp_path: Path,
        script: Sequence[str | Sequence[ReplyPart]] = (),
        verdicts: Sequence[dict[str, object]] = (),
        *,
        leaky: bool = False,
        speech_fails: bool = False,
        speech: SpeechToText | None = None,
        reconnect_delays: tuple[float, ...] = RECONNECT_DELAYS_S,
        origins: tuple[str, ...] = (),
        interviewer: Interviewer | None = None,
        nudge_every_ms: int = 30_000,
        voice: ScriptedVoice | None = None,
        spoken_by: Voice | None = None,
    ) -> None:
        self.store = EventStore(tmp_path / "events.db")
        self.clock = FakeClock(START_MS)
        self.service = SessionService(self.store, self.clock, PROBLEMS)
        self.voice = voice or ScriptedVoice(seconds_per_line=0.1)
        if interviewer is None:
            interviewer = (
                ModelInterviewer(
                    Leaky(),
                    GUARDS,
                    {"coding": TIMING, "design": TIMING},
                    roles_by_problem(ROLES),
                )
                if leaky
                else ScriptedInterviewer(script)
            )
        self.hub = VoiceHub()
        parts = AppParts(
            service=self.service,
            problems=PROBLEMS,
            interviewer=ScriptedInterviewer(),
            files={
                p: load_candidate_files(f, PROBLEMS[p].interview_type) for p, f in FOLDERS.items()
            },
            voice=VoiceParts(
                speech=speech or TextInSpeechToText(fail=speech_fails),
                voice=spoken_by or self.voice,
                listener=Listener(Judge(verdicts), GUARDS),
                interviewer=interviewer,
                origins=origins,
                tick_s=0.01,
                nudge_every_ms=nudge_every_ms,
                reconnect_delays=reconnect_delays,
                hub=self.hub,
            ),
        )
        self.client = TestClient(
            create_app(parts), raise_server_exceptions=False, base_url="http://127.0.0.1"
        )

    def start(self, mode: str = "voice") -> str:
        response = self.client.post(
            "/api/sessions", json={"problem_id": "shared-case", "mode": mode}
        )
        assert response.status_code == 201, response.text
        return str(response.json()["session_id"])

    def start_two(self) -> str:
        """A spoken interview of two questions, the second of them ``shared-case``."""
        response = self.client.post(
            "/api/sessions", json={"problem_ids": ["token-budget", "shared-case"], "mode": "voice"}
        )
        assert response.status_code == 201, response.text
        return str(response.json()["session_id"])

    def next_question(self, sid: str, from_question: int = 0) -> None:
        response = self.client.post(
            f"/api/sessions/{sid}/next-question", json={"from_question": from_question}
        )
        assert response.status_code == 200, response.text
        assert response.json()["question_index"] == 1

    def connect(self, sid: str, headers: dict[str, str] | None = None) -> Any:
        return self.client.websocket_connect(
            f"ws://127.0.0.1/api/sessions/{sid}/voice",
            headers=ORIGIN if headers is None else headers,
        )

    def events(self, sid: str) -> list[Any]:
        return [e.event for e in self.store.read(SessionId(sid))]


def frame(ws: WebSocketTestSession, kind: str, limit: int = 200) -> dict[str, Any]:
    """The next JSON frame of this type, skipping audio and other frames."""
    for _ in range(limit):
        message = ws.receive()
        if message.get("text") is not None:
            import json

            data: dict[str, Any] = json.loads(message["text"])
            if data["type"] == kind:
                return data
    raise AssertionError(f"no {kind} frame")


def talk(ws: WebSocketTestSession, text: str) -> None:
    ws.send_bytes(b"SAY:" + text.encode())


def doing(conductor: Conductor) -> str:
    """What the conductor's input loop is doing. Run on the conductor's event loop."""
    for task in asyncio.all_tasks():
        at: Any = task.get_coro()
        if at.cr_code is not Conductor._run_floor.__code__:
            continue
        held = at.cr_frame.f_locals
        if held["self"] is not conductor:
            continue
        inside = []
        while (at := getattr(at, "cr_await", None)) is not None and hasattr(at, "cr_code"):
            inside.append(at.cr_code.co_name)
        if inside[:1] == ["get"]:
            return "it was waiting for an input"
        return f"it was handling {type(held['item']).__name__} in {' > '.join(inside)}"
    return "its loop had ended"


async def taken_in_turn(conductor: Conductor, wait_s: float) -> None:
    """Queue a marker and wait for the conductor to take it. Inputs are handled one at a time, in
    order, so everything ahead of it is then done. The queue need not be empty: ticks keep
    arriving, and on a slow machine they arrive faster than they are handled."""
    marker = Tick()
    waiting: deque[object] = conductor._inputs._queue  # type: ignore[attr-defined]
    ahead_at_first = len(waiting)
    await conductor._inputs.put(marker)
    give_up = time.monotonic() + wait_s
    while any(item is marker for item in waiting):
        if time.monotonic() >= give_up:
            ahead = next(i for i, item in enumerate(waiting) if item is marker)
            raise AssertionError(
                f"the conductor stopped taking inputs: {doing(conductor)}. After {wait_s} s, "
                f"{ahead} of the {ahead_at_first} inputs ahead of the marker were still waiting"
            )
        await asyncio.sleep(0.001)


def settle(rig: VoiceRig, wait_s: float = 5) -> None:
    """Wait until each conductor has handled what it has been told so far. It times speech when
    it handles it, so a clock moved sooner would move the words later too."""
    for conductor in list(rig.hub._live.values()):
        loop = conductor._loop
        if loop is None or loop.is_closed():
            continue
        waited = asyncio.run_coroutine_threadsafe(taken_in_turn(conductor, wait_s), loop)
        try:
            waited.result(wait_s + 5)
        except TimeoutError:
            raise AssertionError("the conductor's event loop was blocked or had stopped") from None


def pause(rig: VoiceRig, ms: int) -> None:
    """Move the server's clock through a silence, giving the conductor's ticks time to run."""
    for _ in range(ms // 500):
        settle(rig)
        rig.clock.advance(500)
        time.sleep(0.03)


def answered(rig: VoiceRig, ws: WebSocketTestSession, text: str) -> dict[str, Any]:
    """Say something, stay quiet until the interviewer speaks, and let its line play to the end."""
    talk(ws, text)
    assert frame(ws, "caption")["final"] is True
    pause(rig, 3_000)
    say = frame(ws, "say")
    ws.send_json({"type": "played", "utterance_id": say["utterance_id"], "ms": 900, "done": True})
    return say


Handle = Callable[[Conductor, Input], Awaitable[None]]


async def ends_its_loop(conductor: Conductor, item: Input) -> None:
    raise asyncio.CancelledError


async def never_returns(conductor: Conductor, item: Input) -> None:
    await asyncio.sleep(3_600)


def handle_with(monkeypatch: pytest.MonkeyPatch, handle: Handle) -> threading.Event:
    """Make every conductor handle its inputs this way. Set once the first one is taken."""
    taken = threading.Event()

    async def handling(conductor: Conductor, item: Input) -> None:
        taken.set()
        await handle(conductor, item)

    monkeypatch.setattr(Conductor, "_handle", handling)
    monkeypatch.setattr("interviewloop.voice.conductor.FLUSH_TIMEOUT_S", 0.1)
    return taken


@pytest.mark.parametrize(
    ("handle", "doing"),
    [
        (ends_its_loop, "its loop had ended"),
        (never_returns, "it was handling Tick in handling > never_returns > sleep"),
    ],
)
def test_settle_says_what_a_stopped_conductor_was_doing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, handle: Handle, doing: str
) -> None:
    taken = handle_with(monkeypatch, handle)
    rig = VoiceRig(tmp_path)
    with rig.connect(rig.start()):
        assert taken.wait(5)
        with pytest.raises(AssertionError, match="the conductor stopped taking inputs") as failed:
            settle(rig, wait_s=0.2)
    assert doing in str(failed.value)


def test_settle_returns_when_inputs_arrive_faster_than_they_are_handled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The queue is then never empty, as on a slow machine, and the conductor is still working."""
    handle = Conductor._handle

    async def slowly(conductor: Conductor, item: Input) -> None:
        await asyncio.sleep(0.03)  # about three ticks arrive meanwhile
        await handle(conductor, item)

    taken = handle_with(monkeypatch, slowly)
    rig = VoiceRig(tmp_path)
    with rig.connect(rig.start()):
        assert taken.wait(5)
        settle(rig)


def test_a_spoken_turn_is_captioned_answered_aloud_and_written(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["Who are the users?"])
    sid = rig.start()
    with rig.connect(sid) as ws:
        assert frame(ws, "ready") == {"type": "ready"}
        say = answered(rig, ws, "Several agents share one case and refunds move money.")
        assert say["kind"] == "reply" and say["text"] == "Who are the users?"
        written = frame(ws, "event")["event"]
        assert written["event"]["source"] == "speech"
        assert frame(ws, "event")["event"]["event"]["text"] == "Who are the users?"
        assert "stage" in frame(ws, "state")["state"]
    kinds = [(type(e).__name__, getattr(e, "source", None)) for e in rig.events(sid)]
    assert kinds == [("PhaseEntered", None), ("Turn", "speech"), ("Turn", "typed")]
    assert rig.voice.lines[-1] == "Who are the users?"


def test_the_reply_audio_follows_its_say_frame(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["Who are the users?"])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        frame(ws, "say")
        audio = ws.receive()
        assert audio.get("bytes") and len(audio["bytes"]) > 0


class DyingVoice(ScriptedVoice):
    """A voice that plays a little of each line and then fails."""

    async def speak(self, text: str) -> AsyncIterator[bytes]:
        yield b"\x00" * 480
        raise SpeechUnavailable("the voice stopped answering")


def test_a_line_whose_voice_fails_is_written_and_later_frames_arrive(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["Who are the users?"], voice=DyingVoice())
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        answered(rig, ws, "Several agents share one case.")
        assert frame(ws, "event")["event"]["event"]["source"] == "speech"
        assert frame(ws, "event")["event"]["event"]["text"] == "Who are the users?"
        assert "stage" in frame(ws, "state")["state"]


def test_a_line_talked_over_is_written_cut_to_what_was_heard(tmp_path: Path) -> None:
    line = "Who are the users of this system and what do they need from it today?"
    rig = VoiceRig(tmp_path, [line])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        say = frame(ws, "say")
        ws.send_json({"type": "talked_over", "utterance_id": say["utterance_id"], "ms": 20})
        written = frame(ws, "event")["event"]["event"]
        while written["text"] != line and written["speaker"] != "interviewer":
            written = frame(ws, "event")["event"]["event"]
    said = [e for e in rig.events(sid) if isinstance(e, Turn) and e.speaker == "interviewer"]
    assert len(said) == 1 and said[0].text != line and line.startswith(said[0].text)


def test_a_redirect_is_asked_aloud_and_written_as_a_redirect_probe(tmp_path: Path) -> None:
    misread = {
        "assessment": "misread",
        "finished": True,
        "reason": "one agent per case",
        "redirect": "The statement says each case is worked by several AI agents. How?",
    }
    rig = VoiceRig(tmp_path, [], [misread, misread])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Each case gets exactly one agent for its whole life.")
        pause(rig, 3_000)
        talk(ws, "So nothing is shared and I need no locking.")
        pause(rig, 3_000)
        say = frame(ws, "say")
        assert say["kind"] == "ask" and "several AI agents" in say["text"]
        ws.send_json(
            {"type": "played", "utterance_id": say["utterance_id"], "ms": 3000, "done": True}
        )
        frame(ws, "state")
    probes = [e for e in rig.events(sid) if isinstance(e, Probe)]
    assert [p.topic for p in probes] == [policy.REDIRECT_TOPIC]


def test_a_stage_change_in_a_spoken_reply_is_written_before_the_reply(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, [[EnterStage("estimation"), Said("How many cases a day?")]])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        answered(rig, ws, "I have the requirements now, let us estimate.")
        frame(ws, "state")
    kinds = [type(e).__name__ for e in rig.events(sid)]
    assert kinds == ["PhaseEntered", "Turn", "PhaseEntered", "Turn"]


def test_a_leaking_reply_is_withheld_aloud_and_in_the_log(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, leaky=True)
    sid = rig.start()
    hint = PROBLEMS["shared-case"].hints[0].text
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        say = answered(rig, ws, "What would you do about the shared case?")
        assert say["text"] == FALLBACK_LINE
        frame(ws, "state")
    # Nothing unchecked reaches the voice.
    assert all(hint not in line for line in rig.voice.lines)
    said = [e.text for e in rig.events(sid) if isinstance(e, Turn) and e.speaker == "interviewer"]
    assert said == [FALLBACK_LINE]


def test_a_wrong_origin_is_refused(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path)
    sid = rig.start()
    with pytest.raises(WebSocketDisconnect), rig.connect(sid, {"origin": "https://evil.example"}):
        pass
    with pytest.raises(WebSocketDisconnect), rig.connect(sid, {}):
        pass


def test_a_listed_origin_is_allowed(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, origins=("http://localhost:5173",))
    sid = rig.start()
    with rig.connect(sid, {"origin": "http://localhost:5173"}) as ws:
        assert frame(ws, "ready")["type"] == "ready"


def test_a_rebound_page_cannot_open_the_voice_socket(tmp_path: Path) -> None:
    """DNS rebinding (security review 2026-12-24, H1): the page's name now points at this machine,
    so its Host and Origin agree with each other, and neither is this server's."""
    rig = VoiceRig(tmp_path, origins=("http://localhost:5173",))
    sid = rig.start()
    url = f"ws://evil.example:8770/api/sessions/{sid}/voice"
    for origin in ("http://evil.example:8770", "http://localhost:5173"):
        with (
            pytest.raises(WebSocketDisconnect),
            rig.client.websocket_connect(url, headers={"origin": origin}),
        ):
            pass
    assert rig.voice.lines == []
    # The refused attempts did not hold the session: the app can still open it.
    with rig.connect(sid) as ws:
        assert frame(ws, "ready")["type"] == "ready"


@pytest.mark.parametrize(
    "base", ["ws://127.0.0.1:8000", "ws://localhost:8000", "ws://[::1]:8000", "ws://localhost:5173"]
)
def test_the_app_on_a_local_address_opens_the_voice_socket(tmp_path: Path, base: str) -> None:
    """`serve` on any loopback name, or the Vite dev server, which passes its own Host through."""
    rig = VoiceRig(tmp_path)
    sid = rig.start()
    origin = base.replace("ws://", "http://")
    url = f"{base}/api/sessions/{sid}/voice"
    with rig.client.websocket_connect(url, headers={"origin": origin}) as ws:
        assert frame(ws, "ready")["type"] == "ready"


def test_a_second_connection_text_session_or_unknown_session_is_refused(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        with pytest.raises(WebSocketDisconnect), rig.connect(sid):
            pass
    text = rig.start(mode="text")
    for other in (text, "no-such-session"):
        with pytest.raises(WebSocketDisconnect), rig.connect(other):
            pass


def test_speech_failure_sends_fallback_and_typing_still_works(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["Typed reply."], speech_fails=True)
    sid = rig.start()
    with rig.connect(sid) as ws:
        assert frame(ws, "fallback")["reason"]
        typed = rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "I will type."})
        assert typed.status_code == 200
    assert [
        e.source for e in rig.events(sid) if isinstance(e, Turn) and e.speaker == "candidate"
    ] == ["typed"]


class MeteredSpeech:
    """The real speech adapters behind one spend guard, with a connection that only counts."""

    LISTEN = "gemini-transcribe-live-1"
    SPEAK = "gemini-3.8-live"

    def __init__(self, tmp_path: Path, cap: float, *, paid: bool = True) -> None:
        self.guard = SpendGuard(SpendLedger(tmp_path / "spend.db"), PriceTable.load(), cap)
        self.dialled = 0
        key = SecretStr("placeholder")
        self.listen = GeminiSpeechToText(
            self.LISTEN, key, connect=self._connect, meter=self._meter(self.LISTEN, paid)
        )
        self.speak = GeminiVoice(
            self.SPEAK, key, connect=self._connect, meter=self._meter(self.SPEAK, paid)
        )

    def _meter(self, model: str, paid: bool) -> SpeechMeter:
        spec = f"gemini:{model}"
        return SpeechMeter(self.guard, spec, speech_price(PriceTable.load(), spec, paid=paid))

    def _connect(self, url: str, headers: dict[str, str]) -> Any:
        self.dialled += 1
        raise SpeechUnavailable("no network in tests")

    def rig(self, tmp_path: Path) -> VoiceRig:
        return VoiceRig(tmp_path, speech=self.listen, spoken_by=self.speak)


# The 55 minutes of the shared-case problem cost 0.62 dollars of listening and 1.24 of the voice.
COVERS_EACH_PART_ONLY = 1.50


def test_paid_speech_the_cap_covers_only_in_parts_is_refused_with_the_reason(
    tmp_path: Path,
) -> None:
    speech = MeteredSpeech(tmp_path, COVERS_EACH_PART_ONLY)
    rig = speech.rig(tmp_path)
    sid = rig.start()
    with rig.connect(sid) as ws, pytest.raises(WebSocketDisconnect) as refused:
        ws.receive_json()
    assert refused.value.code == 4402
    assert "spending cap is reached" in refused.value.reason
    assert "ype your answers" in refused.value.reason
    assert speech.dialled == 0
    typed = rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "I will type."})
    assert typed.status_code == 200


def test_paid_speech_is_checked_for_the_time_left_only(tmp_path: Path) -> None:
    speech = MeteredSpeech(tmp_path, COVERS_EACH_PART_ONLY)
    rig = speech.rig(tmp_path)
    sid = rig.start()
    rig.clock.advance_minutes(25)
    with rig.connect(sid) as ws:
        assert frame(ws, "fallback")["reason"]  # speech was tried, and has no network here
    assert speech.dialled > 0


def test_paid_speech_the_cap_covers_is_opened(tmp_path: Path) -> None:
    speech = MeteredSpeech(tmp_path, cap=1.90)
    rig = speech.rig(tmp_path)
    with rig.connect(rig.start()) as ws:
        assert frame(ws, "fallback")["reason"]
    assert speech.dialled > 0


def test_free_speech_is_opened_whatever_the_cap(tmp_path: Path) -> None:
    speech = MeteredSpeech(tmp_path, cap=0.0, paid=False)
    rig = speech.rig(tmp_path)
    with rig.connect(rig.start()) as ws:
        assert frame(ws, "fallback")["reason"]
    assert speech.dialled > 0


def test_ending_writes_the_words_heard_and_stops_a_line_playing(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["Who are the users of this system?"])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        say = frame(ws, "say")
        talk(ws, "and the refunds")  # heard while the line plays: not yet written
        ended = rig.client.post(f"/api/sessions/{sid}/end")
        assert ended.status_code == 200 and ended.json()["ended"] is True
        assert frame(ws, "stop")["utterance_id"] == say["utterance_id"]
    texts = [e.text for e in rig.events(sid) if isinstance(e, Turn) and e.speaker == "candidate"]
    assert texts == ["Several agents share one case.", "and the refunds"]


def by_question(rig: VoiceRig, sid: str) -> list[list[str]]:
    """The words said in each question, by either side."""
    questions: list[list[str]] = [[]]
    for event in rig.events(sid):
        if isinstance(event, QuestionStarted):
            questions.append([])
        elif isinstance(event, Turn):
            questions[-1].append(event.text)
    return questions


def answered_on_the_second(rig: VoiceRig, ws: WebSocketTestSession, sid: str) -> dict[str, Any]:
    """Speak on the second question, and return the line said back. The log is read first, since
    waiting for a frame from a conductor that has stopped would never end."""
    talk(ws, "Several agents share one case.")
    pause(rig, 3_000)
    assert by_question(rig, sid)[1] == ["Several agents share one case."]
    return frame(ws, "say")


def test_after_next_question_speech_is_written_and_answered(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["What does the budget cover?", "Who are the users?"])
    sid = rig.start_two()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "I would count tokens per call.")
        pause(rig, 3_000)
        say = frame(ws, "say")
        talk(ws, "and refuse the rest")  # heard while the line plays: not yet written
        rig.next_question(sid)
        assert frame(ws, "stop")["utterance_id"] == say["utterance_id"]
        reply = answered_on_the_second(rig, ws, sid)
        assert reply["kind"] == "reply" and reply["text"] == "Who are the users?"
        ws.send_json(
            {"type": "played", "utterance_id": reply["utterance_id"], "ms": 900, "done": True}
        )
        settle(rig)
        ended = rig.client.post(f"/api/sessions/{sid}/end")
        assert ended.status_code == 200 and ended.json()["ended"] is True
    assert by_question(rig, sid) == [
        ["I would count tokens per call.", "and refuse the rest"],
        ["Several agents share one case.", "Who are the users?"],
    ]


def test_a_repeat_of_next_question_does_not_stop_the_line_playing(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["Who are the users?"])
    sid = rig.start_two()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        rig.next_question(sid)
        say = answered_on_the_second(rig, ws, sid)
        rig.next_question(sid)
        ws.send_json(
            {"type": "played", "utterance_id": say["utterance_id"], "ms": 900, "done": True}
        )
        settle(rig)
    assert by_question(rig, sid) == [[], ["Several agents share one case.", "Who are the users?"]]


class MidSentence(TextInTranscription):
    """``INTERIM:words`` is heard with no final yet, and ``FINAL:words`` is the final alone."""

    async def send(self, pcm: bytes) -> None:
        kind, _, words = pcm.decode().partition(":")
        if kind == "INTERIM":
            await self._heard.put(SpeechStarted())
            await self._heard.put(Interim(words))
        elif kind == "FINAL":
            await self._heard.put(SpeechStopped())
            await self._heard.put(Final(words))


class MidSentenceSpeech:
    meter = None

    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[MidSentence]:
        yield MidSentence()


@pytest.mark.parametrize(
    ("final", "second"),
    [
        ("I'd refuse the rest.", []),  # the same words, in their final form
        ("I'd refuse the rest. Now several agents share it.", ["Now several agents share it."]),
        ("Several agents share one customer case.", ["Several agents share one customer case."]),
    ],
    ids=["same-words", "more-words", "new-words"],
)
def test_words_written_mid_sentence_at_next_question_are_not_written_again(
    tmp_path: Path, final: str, second: list[str]
) -> None:
    rig = VoiceRig(tmp_path, [[]], speech=MidSentenceSpeech())
    sid = rig.start_two()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        ws.send_bytes(b"INTERIM:I'd refuse the rest")
        frame(ws, "caption")
        rig.next_question(sid)
        ws.send_bytes(b"FINAL:" + final.encode())
        assert frame(ws, "caption")["final"] is True
        pause(rig, policy.TURN_SILENCE_MS + 500)  # long enough for a turn to be written
        settle(rig)
    assert by_question(rig, sid) == [["I'd refuse the rest"], second]


def test_a_reconnect_continues_from_the_log(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["First reply.", "Second reply."])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        answered(rig, ws, "Several agents share one case.")
        frame(ws, "state")
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        say = answered(rig, ws, "Refunds move real money.")
        assert say["text"] == "Second reply."
        frame(ws, "state")
    candidate = [e for e in rig.events(sid) if isinstance(e, Turn) and e.speaker == "candidate"]
    assert [t.text for t in candidate] == [
        "Several agents share one case.",
        "Refunds move real money.",
    ]


class ByWords:
    """Answers by the words of the candidate's last turn, so a draft thrown away changes nothing.
    Offers a hint in quiet time once ``offer`` is set."""

    offer = False

    async def reply(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        last = ctx.events[-1].event
        text = last.text if isinstance(last, Turn) else ""
        if "stuck" in text:
            yield GiveHint()
        elif "estimate" in text:
            yield EnterStage("estimation")
            yield Said("How many cases a day?")
        else:
            yield Said("What else?")

    async def nudge(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        if self.offer:
            self.offer = False
            yield OfferHint()


def test_a_whole_spoken_design_interview_writes_turns_a_stage_a_redirect_and_hints(
    tmp_path: Path,
) -> None:
    misread = {
        "assessment": "misread",
        "finished": True,
        "reason": "one agent per case",
        "redirect": "The statement says each case is worked by several AI agents. How?",
    }
    on_track = {"assessment": "on_track", "finished": True, "reason": "ok", "redirect": ""}
    interviewer = ByWords()
    rig = VoiceRig(
        tmp_path, verdicts=[on_track, misread, misread], interviewer=interviewer, nudge_every_ms=500
    )
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        answered(rig, ws, "I have the requirements now, let us estimate.")
        frame(ws, "state")
        talk(ws, "Each case gets exactly one agent for its whole life.")
        frame(ws, "caption")
        pause(rig, 3_500)  # past 3 s of silence, so this passage is a turn of its own
        ask = answered(rig, ws, "So nothing is shared and I need no locking.")
        assert ask["kind"] == "ask"
        frame(ws, "state")
        hint = answered(rig, ws, "I am stuck on how the agents share a case.")
        assert hint["text"] == PROBLEMS["shared-case"].hints[0].text
        frame(ws, "state")
        interviewer.offer = True
        pause(rig, 2_000)
        offer = frame(ws, "say")
        assert offer["kind"] == "hint_offer"
        ws.send_json(
            {"type": "played", "utterance_id": offer["utterance_id"], "ms": 900, "done": True}
        )
        frame(ws, "state")
    events = rig.events(sid)
    assert [type(e).__name__ for e in events] == [
        "PhaseEntered",
        "Turn",
        "PhaseEntered",
        "Turn",
        "Turn",
        "Turn",
        "Probe",
        "Turn",
        "Hint",
        "Probe",
    ]
    assert isinstance(events[2], PhaseEntered) and events[2].phase == "estimation"
    probes = [e for e in events if isinstance(e, Probe)]
    assert [p.topic for p in probes] == [policy.REDIRECT_TOPIC, "hint_offer"]
    assert [e.level for e in events if isinstance(e, Hint)] == [1]
    assert {e.source for e in events if isinstance(e, Turn) and e.speaker == "candidate"} == {
        "speech"
    }


class Dropping(TextInTranscription):
    """Speech that can lose its connection: ``DROP`` ends it, ``HALF:words`` ends it while the
    candidate is mid-sentence, and ``DEAD`` makes a send on the first connection fail without the
    reader noticing."""

    def __init__(self, *, first: bool) -> None:
        super().__init__()
        self._first = first

    async def send(self, pcm: bytes) -> None:
        if pcm == b"DEAD":
            if self._first:
                raise SpeechUnavailable("the speech connection closed")
            return
        if pcm.startswith(b"HALF:"):
            for event in (SpeechStarted(), Interim(pcm[5:].decode())):
                await self._heard.put(event)
        if pcm == b"DROP" or pcm.startswith(b"HALF:"):
            await self._heard.put(None)
            return
        await super().send(pcm)

    async def events(self) -> AsyncIterator[SpeechEvent]:
        async for event in super().events():
            yield event
        raise SpeechUnavailable("the speech connection closed")


class DroppingSpeech:
    meter = None

    def __init__(self, *, opens: int = 99) -> None:
        self._opens = opens
        self.opened = 0

    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[Dropping]:
        if self.opened >= self._opens:
            raise SpeechUnavailable("no connection")
        self.opened += 1
        yield Dropping(first=self.opened == 1)


def spoken(rig: VoiceRig, sid: str) -> list[str]:
    return [e.text for e in rig.events(sid) if isinstance(e, Turn) and e.source == "speech"]


@pytest.mark.parametrize("lost", [b"DROP", b"DEAD"])
def test_a_lost_speech_connection_is_opened_again_and_audio_is_kept(
    tmp_path: Path, lost: bytes
) -> None:
    speech = DroppingSpeech()
    rig = VoiceRig(tmp_path, ["Who are the users?"], speech=speech, reconnect_delays=(0.2,))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        ws.send_bytes(lost)
        # Said while there is no connection, so it must be heard on the next one.
        say = answered(rig, ws, "Several agents share one case.")
        assert say["text"] == "Who are the users?"
    assert speech.opened == 2
    assert spoken(rig, sid) == ["Several agents share one case."]


def test_words_half_heard_when_speech_drops_are_written_and_marked(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["Go on then."], speech=DroppingSpeech(), reconnect_delays=(0.05,))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        ws.send_bytes(b"HALF:refunds move real")
        frame(ws, "ready")
        pause(rig, 6_000)
    assert spoken(rig, sid) == ["refunds move real [inaudible]"]


def test_speech_that_cannot_be_opened_again_falls_back_to_typing(tmp_path: Path) -> None:
    speech = DroppingSpeech(opens=1)
    rig = VoiceRig(tmp_path, ["Typed reply."], speech=speech, reconnect_delays=(0.01, 0.01))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        ws.send_bytes(b"DROP")
        assert frame(ws, "fallback")["reason"]
        typed = rig.client.post(f"/api/sessions/{sid}/turn", json={"text": "I will type."})
        assert typed.status_code == 200


class StallingVoice(ScriptedVoice):
    """Sends the first piece of one line and then nothing, as a voice that stalls does."""

    def __init__(self, stalls_on: str) -> None:
        super().__init__(seconds_per_line=0.1)
        self._stalls_on = stalls_on

    async def speak(self, text: str) -> AsyncIterator[bytes]:
        async for chunk in super().speak(text):
            yield chunk
            if text == self._stalls_on:
                await asyncio.sleep(3_600)


def logged(caplog: pytest.LogCaptureFixture, phrase: str) -> str:
    """The one log line that starts with this phrase."""
    for _ in range(200):
        lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith(phrase)]
        if lines:
            assert len(lines) == 1, lines
            return lines[0]
        time.sleep(0.01)
    raise AssertionError(f"nothing logged {phrase!r}")


LINE = "Who are the users of this system and what do they need from it today?"


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ({"type": "talked_over", "ms": 20, "level": 0.0312}, "talked_over"),
        ({"type": "played", "ms": 900, "done": True}, "played"),
    ],
)
def test_the_log_says_why_a_line_ended_and_holds_none_of_its_words(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    answer: dict[str, object],
    reason: str,
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, [LINE])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        say = frame(ws, "say")
        while not ws.receive().get("bytes"):
            pass
        time.sleep(0.05)  # the rest of the line's audio has been sent
        ws.send_json({**answer, "utterance_id": say["utterance_id"]})
        ended = logged(caplog, "voice line ended")
    assert f"session_id={sid}" in ended and f"reason={reason}" in ended
    assert "words=15" in ended
    if reason == "talked_over":
        assert ended.endswith("kept=3")  # 20 of 100 ms of audio
        assert "level=0.0312" in logged(caplog, "voice talked over")
    assert not any("users" in r.getMessage() or "agents" in r.getMessage() for r in caplog.records)


def test_a_line_that_stops_before_all_its_audio_arrived_is_logged_as_a_gap(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, [LINE], voice=StallingVoice(LINE))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        say = frame(ws, "say")
        while not ws.receive().get("bytes"):
            pass
        ws.send_json(
            {"type": "played", "utterance_id": say["utterance_id"], "ms": 100, "done": True}
        )
        assert "reason=audio_gap" in logged(caplog, "voice line ended")


def test_a_failed_final_write_is_logged_and_the_interview_still_ends(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, ["Who are the users of this system?"])
    write = rig.service.candidate_turn

    def disk_full_on_the_last_words(
        sid: SessionId, text: str, source: TurnSource = "typed"
    ) -> Stored:
        if text == "and the refunds":
            raise sqlite3.OperationalError("database or disk is full")
        return write(sid, text, source)

    monkeypatch.setattr(rig.service, "candidate_turn", disk_full_on_the_last_words)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        frame(ws, "say")
        talk(ws, "and the refunds")  # heard while the line plays: written only at the end
        ended = rig.client.post(f"/api/sessions/{sid}/end")
        assert ended.status_code == 200 and ended.json()["ended"] is True
        failed = logged(caplog, "voice step failed")
        # The conductor is still running, so the browser is told that the interview ended.
        while not frame(ws, "state")["state"]["ended"]:
            pass
    assert failed == f"voice step failed session_id={sid} type=OperationalError"


class Noisy(TextInTranscription):
    """``NOISE`` is a sound that speech to text hears no words in."""

    async def send(self, pcm: bytes) -> None:
        if pcm == b"NOISE":
            for event in (SpeechStarted(), SpeechStopped()):
                await self._heard.put(event)
            return
        await super().send(pcm)


class NoisySpeech:
    meter = None

    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[Noisy]:
        yield Noisy()


def test_a_noise_before_the_reply_does_not_leave_the_candidate_in_silence(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, ["Who are the users?"], speech=NoisySpeech())
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        assert frame(ws, "caption")["final"] is True
        pause(rig, 1_500)  # the reply is drafted, and waits for 2 s of silence
        ws.send_bytes(b"NOISE")
        pause(rig, 4_000)
        eventually(lambda: "Who are the users?" in rig.voice.lines, "the reply is spoken")
    assert rig.voice.lines.count("Who are the users?") == 1


def eventually(condition: Callable[[], bool], what: str) -> None:
    for _ in range(300):
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError(f"never happened: {what}")


class Closable(Dropping):
    """Refuses audio once closed, as the real adapter does. ``MID:words`` leaves the candidate
    in the middle of a sentence on a connection that stays up."""

    def __init__(self) -> None:
        super().__init__(first=False)
        self.closed = False

    async def send(self, pcm: bytes) -> None:
        if self.closed:
            raise SpeechUnavailable("speech is not open")
        if pcm.startswith(b"MID:"):
            for event in (SpeechStarted(), Interim(pcm[4:].decode())):
                await self._heard.put(event)
            return
        await super().send(pcm)


class GatedSpeech:
    """Speech whose closing, or whose second connection, can be held back."""

    meter = None

    def __init__(self) -> None:
        self.opening = 0
        self.opened = 0
        self.may_open = threading.Event()
        self.may_close = threading.Event()
        self.may_open.set()
        self.may_close.set()

    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[Closable]:
        self.opening += 1
        while self.opening > 1 and not self.may_open.is_set():
            await asyncio.sleep(0.01)
        self.opened += 1
        transcription = Closable()
        try:
            yield transcription
        finally:
            transcription.closed = True
            while not self.may_close.is_set():
                await asyncio.sleep(0.01)


def test_muted_audio_is_not_heard_and_unmuting_listens_on_a_new_connection(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    speech = GatedSpeech()
    rig = VoiceRig(tmp_path, ["Who are the users?"], speech=speech)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        ws.send_json({"type": "mute"})
        talk(ws, "This was said while muted.")
        assert logged(caplog, "voice muted") == f"voice muted session_id={sid}"
        ws.send_json({"type": "unmute"})
        eventually(lambda: speech.opening == 2, "a second connection")
        frame(ws, "ready")
        answered(rig, ws, "Several agents share one case.")
        assert logged(caplog, "voice unmuted") == f"voice unmuted session_id={sid}"
    assert speech.opened == 2
    assert spoken(rig, sid) == ["Several agents share one case."]


def test_muting_mid_sentence_leaves_the_interviewer_waiting_and_drops_the_half_sentence(
    tmp_path: Path,
) -> None:
    # Pinned, odd: the turn-taking core is not told that speech stopped, so while muted it
    # still thinks the candidate is talking. It writes and answers nothing until 5 s with no words.
    speech = GatedSpeech()
    rig = VoiceRig(tmp_path, ["Who are the users?"], speech=speech, reconnect_delays=(0.01,))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        ws.send_bytes(b"MID:and the refunds")
        assert frame(ws, "caption")["final"] is True
        assert frame(ws, "caption")["final"] is False
        ws.send_json({"type": "mute"})
        pause(rig, 4_000)  # longer than the silence that writes a turn
        assert spoken(rig, sid) == []
        ws.send_json({"type": "unmute"})
        eventually(lambda: speech.opening == 2, "a second connection")
        frame(ws, "ready")
        # A connection lost now must not bring back the half sentence from before the mute.
        ws.send_bytes(b"DROP")
        frame(ws, "ready")
        answered(rig, ws, "Refunds move real money.")
    assert spoken(rig, sid) == ["Several agents share one case. Refunds move real money."]


def test_audio_sent_while_unmuting_is_still_connecting_is_treated_as_a_lost_connection(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Pinned, odd: until the new connection is ready, audio goes to the one closed by mute.
    caplog.set_level(logging.INFO, logger="interviewloop")
    speech = GatedSpeech()
    rig = VoiceRig(tmp_path, ["Who are the users?"], speech=speech, reconnect_delays=(0.01,))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        ws.send_json({"type": "mute"})
        speech.may_open.clear()
        ws.send_json({"type": "unmute"})
        eventually(lambda: speech.opening == 2, "the second connection starting to open")
        talk(ws, "Several agents share one case.")
        lost = logged(caplog, "speech lost")
        speech.may_open.set()
        frame(ws, "ready")
        assert frame(ws, "caption")["text"] == "Several agents share one case."
    assert lost == f"speech lost session_id={sid} error=SpeechUnavailable try=1"


def test_unmuting_before_the_muted_connection_has_closed_opens_nothing_until_audio_arrives(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Pinned, odd: unmute sees the old listener still closing and starts no new one.
    caplog.set_level(logging.INFO, logger="interviewloop")
    speech = GatedSpeech()
    rig = VoiceRig(tmp_path, ["Who are the users?"], speech=speech, reconnect_delays=(0.01,))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        speech.may_close.clear()
        ws.send_json({"type": "mute"})
        ws.send_json({"type": "unmute"})
        logged(caplog, "voice unmuted")
        speech.may_close.set()
        time.sleep(0.1)
        assert speech.opening == 1
        talk(ws, "Several agents share one case.")
        frame(ws, "ready")
        assert frame(ws, "caption")["text"] == "Several agents share one case."
        assert "try=1" in logged(caplog, "speech lost")


def test_a_browser_frame_that_does_not_parse_is_refused_and_the_socket_stays(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, ["Who are the users?"])
    sid = rig.start()
    refused = f"voice frame refused session_id={sid}"
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        for sent in ("not json", '{"type": "sing"}', '{"type": "played"}'):
            ws.send_text(sent)
        talk(ws, "Several agents share one case.")
        assert frame(ws, "caption")["final"] is True
    assert [r.getMessage() for r in caplog.records].count(refused) == 3


class FailsFirst(ScriptedVoice):
    """A voice that fails on the first line asked of it, and then works."""

    def __init__(self) -> None:
        super().__init__(seconds_per_line=0.1)
        self.asked: list[str] = []

    async def speak(self, text: str) -> AsyncIterator[bytes]:
        self.asked.append(text)
        if len(self.asked) == 1:
            raise SpeechUnavailable("the voice did not answer")
        async for chunk in super().speak(text):
            yield chunk


def test_one_fixed_line_that_cannot_be_prepared_stops_the_preparing_and_not_the_interview(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    voice = FailsFirst()
    rig = VoiceRig(tmp_path, ["Who are the users?"], voice=voice)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        failed = logged(caplog, "fixed line not prepared")
        time.sleep(0.05)
        # The other fixed lines are not tried.
        assert voice.asked == [policy.GO_ON_LINE]
        answered(rig, ws, "Several agents share one case.")
    assert failed == f"fixed line not prepared session_id={sid} error=SpeechUnavailable"
    assert voice.asked == [policy.GO_ON_LINE, "Who are the users?"]


class FailsToSend(Closable):
    async def send(self, pcm: bytes) -> None:
        raise SpeechUnavailable("the speech connection closed")


class FirstSendFails(GatedSpeech):
    @asynccontextmanager
    async def open(self, vocabulary: list[str]) -> AsyncIterator[Closable]:
        self.opened += 1
        yield FailsToSend() if self.opened == 1 else Closable()


def test_the_audio_that_could_not_be_sent_is_sent_on_the_next_connection(tmp_path: Path) -> None:
    speech = FirstSendFails()
    rig = VoiceRig(tmp_path, ["Who are the users?"], speech=speech, reconnect_delays=(0.01,))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        eventually(lambda: spoken(rig, sid) != [], "the turn being written")
    assert speech.opened == 2
    assert spoken(rig, sid) == ["Several agents share one case."]


def test_only_the_newest_audio_is_kept_while_there_is_no_connection(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(
        tmp_path, ["Who are the users?"], speech=DroppingSpeech(), reconnect_delays=(0.3,)
    )
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        ws.send_bytes(b"DROP")
        logged(caplog, "speech lost")
        talk(ws, "This is too old to keep.")
        ws.send_bytes(bytes(HELD_BYTES))
        answered(rig, ws, "Several agents share one case.")
    assert spoken(rig, sid) == ["Several agents share one case."]


def test_a_spoken_turn_the_session_refuses_is_logged_and_still_answered(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pinned, odd: the reply to words that were not written is still spoken and written.
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, ["Who are the users?"])

    def refuse(sid: SessionId, text: str, source: TurnSource = "typed") -> Stored:
        raise SessionClosedError("not now")

    monkeypatch.setattr(rig.service, "candidate_turn", refuse)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        eventually(lambda: "Who are the users?" in rig.voice.lines, "the reply being spoken")
        say = frame(ws, "say")
        assert say["text"] == "Who are the users?"
        ws.send_json(
            {"type": "played", "utterance_id": say["utterance_id"], "ms": 900, "done": True}
        )
        frame(ws, "state")
        refused = logged(caplog, "spoken turn not written")
    assert refused == f"spoken turn not written session_id={sid} reason=SessionClosedError"
    assert [e.text for e in rig.events(sid) if isinstance(e, Turn)] == ["Who are the users?"]


def test_a_spoken_line_the_session_refuses_is_logged_and_the_interview_goes_on(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, ["First reply.", "Second reply."])
    write = rig.service.interviewer_turn

    def refuse_the_first(sid: SessionId, text: str) -> Stored:
        if text == "First reply.":
            raise ActionRefused("not now")
        return write(sid, text)

    monkeypatch.setattr(rig.service, "interviewer_turn", refuse_the_first)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        answered(rig, ws, "Several agents share one case.")
        refused = logged(caplog, "spoken line not written")
        answered(rig, ws, "Refunds move real money.")
        eventually(
            lambda: any(isinstance(e, Turn) and e.text == "Second reply." for e in rig.events(sid)),
            "the second reply being written",
        )
    assert refused == f"spoken line not written session_id={sid} reason=ActionRefused"
    assert not any(isinstance(e, Turn) and e.text == "First reply." for e in rig.events(sid))


def test_a_listener_that_raises_is_logged_and_the_turn_is_taken_as_unfinished(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")

    async def broken(self: Judge, request: ModelRequest, schema: type[T]) -> Completion[T]:
        raise RuntimeError("the listener broke")

    monkeypatch.setattr(Judge, "complete_json", broken)
    rig = VoiceRig(tmp_path, ["Who are the users?"])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        failed = logged(caplog, "listener failed")
        # A finished point would be answered by now.
        assert "Who are the users?" not in rig.voice.lines
        pause(rig, 6_000)  # 9 s in all: an unfinished thought waits 10 s
        assert "Who are the users?" not in rig.voice.lines
        pause(rig, 3_000)
        eventually(lambda: "Who are the users?" in rig.voice.lines, "the reply being spoken")
    assert failed == f"listener failed session_id={sid} type=RuntimeError"


def verdict_lines(caplog: pytest.LogCaptureFixture, count: int) -> list[str]:
    """The first ``count`` listener verdicts in the log."""
    lines: list[str] = []
    for _ in range(200):
        messages = [r.getMessage() for r in caplog.records]
        lines = [m for m in messages if m.startswith("listener verdict")]
        if len(lines) >= count:
            return lines
        time.sleep(0.01)
    raise AssertionError(f"{len(lines)} verdicts logged, not {count}")


def test_each_listener_verdict_is_logged_without_its_reason_redirect_or_the_words(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    verdicts: list[dict[str, object]] = [
        {
            "assessment": "detour",
            "finished": False,
            "reason": "stuck on zebra sizes",
            "redirect": "How does the giraffe get its first reply?",
        },
        {"assessment": "question_to_you", "finished": True, "reason": "asks about zebra"},
    ]
    rig = VoiceRig(tmp_path, ["Assume a short text."], verdicts)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "The walrus table needs a wide column.")
        pause(rig, 3_000)
        verdict_lines(caplog, 1)
        talk(ws, "What is the maximum length of the walrus text?")
        pause(rig, 3_000)
        lines = verdict_lines(caplog, 2)
    start = f"listener verdict session_id={sid}"
    assert lines == [
        f"{start} assessment=detour finished=False redirect_kept=True",
        f"{start} assessment=question_to_you finished=True redirect_kept=False",
    ]
    assert {r.name for r in caplog.records if r.getMessage() in lines} == {
        "interviewloop.voice.conductor"
    }
    logs = caplog.text
    assert not any(word in logs for word in ("zebra", "giraffe", "walrus"))


def test_a_listener_call_that_fails_is_not_logged_as_a_verdict(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    answer = Judge.complete_json
    calls = 0

    async def fails_once(self: Judge, request: ModelRequest, schema: type[T]) -> Completion[T]:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ProviderServerError("down")
        return await answer(self, request, schema)

    monkeypatch.setattr(Judge, "complete_json", fails_once)
    rig = VoiceRig(tmp_path)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 1_500)
        logged(caplog, "listener call failed")
        talk(ws, "Each one reads the case first.")
        pause(rig, 1_500)
        lines = verdict_lines(caplog, 1)
    assert lines == [
        f"listener verdict session_id={sid} assessment=on_track finished=True redirect_kept=False"
    ]


class NudgeFailsOnce(ByWords):
    offer = True
    failed = False

    async def nudge(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        if not self.failed:
            self.failed = True
            raise RuntimeError("the nudge broke")
        async for part in super().nudge(ctx):
            yield part


def test_a_nudge_that_raises_is_logged_and_the_next_one_can_offer_a_hint(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, interviewer=NudgeFailsOnce(), nudge_every_ms=500)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        pause(rig, 3_000)
        assert logged(caplog, "nudge failed") == f"nudge failed session_id={sid} type=RuntimeError"
        assert frame(ws, "say")["kind"] == "hint_offer"


class SlowOffer(ByWords):
    """Decides to offer a hint, once, and takes until ``go`` is set to say so."""

    offer = True

    def __init__(self) -> None:
        self.asked = threading.Event()
        self.go = threading.Event()

    async def nudge(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        async for part in super().nudge(ctx):
            self.asked.set()
            while not self.go.is_set():
                await asyncio.sleep(0.001)
            yield part


def test_a_hint_offer_decided_on_the_last_question_is_not_made_on_the_next(tmp_path: Path) -> None:
    interviewer = SlowOffer()
    rig = VoiceRig(tmp_path, interviewer=interviewer, nudge_every_ms=500)
    sid = rig.start_two()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        pause(rig, 1_000)
        assert interviewer.asked.wait(5)
        rig.next_question(sid)
        interviewer.go.set()
        pause(rig, 3_000)
        assert answered_on_the_second(rig, ws, sid)["kind"] == "reply"


class GatedVoice(ScriptedVoice):
    """Records each line asked of it, and holds one line back after its first piece, or before
    it, until ``go`` is set."""

    def __init__(self, holds: str, *, after_first: bool = False) -> None:
        super().__init__(seconds_per_line=0.3)
        self._holds = holds
        self._after_first = after_first
        self.go = threading.Event()
        self.asked: list[str] = []

    async def _wait(self) -> None:
        while not self.go.is_set():
            await asyncio.sleep(0.01)

    async def speak(self, text: str) -> AsyncIterator[bytes]:
        self.asked.append(text)
        held = text == self._holds
        if held and not self._after_first:
            await self._wait()
        async for chunk in super().speak(text):
            yield chunk
            if held and self._after_first:
                await self._wait()


def test_a_stopped_line_sends_no_more_of_its_audio(tmp_path: Path) -> None:
    voice = GatedVoice(LINE, after_first=True)
    rig = VoiceRig(tmp_path, [LINE], voice=voice)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        say = frame(ws, "say")
        while not ws.receive().get("bytes"):
            pass
        assert rig.client.post(f"/api/sessions/{sid}/end").status_code == 200
        voice.go.set()
        after: list[str] = []
        while '"type":"stop"' not in "".join(after):
            message = ws.receive()
            assert message.get("bytes") is None, "audio of a stopped line was sent"
            after.append(message["text"])
    assert f'"utterance_id":{say["utterance_id"]}' in after[-1]


def test_a_reply_waits_for_the_fixed_line_being_prepared_and_goes_before_the_rest(
    tmp_path: Path,
) -> None:
    voice = GatedVoice(policy.GO_ON_LINE)
    rig = VoiceRig(tmp_path, ["Who are the users?"], voice=voice)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        frame(ws, "say")
        time.sleep(0.05)
        # One line at a time is asked of the voice.
        assert voice.asked == [policy.GO_ON_LINE]
        voice.go.set()
        eventually(lambda: len(voice.asked) == 5, "every line being asked for")
    assert voice.asked == [
        policy.GO_ON_LINE,
        "Who are the users?",
        policy.TAKE_YOUR_TIME_LINE,
        policy.FIVE_MINUTES_LINE,
        HINT_OFFER_TEXT,
    ]


def test_a_fixed_line_is_played_from_memory_in_pieces(tmp_path: Path) -> None:
    voice = GatedVoice("")
    interviewer = ByWords()
    rig = VoiceRig(tmp_path, voice=voice, interviewer=interviewer, nudge_every_ms=500)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        eventually(lambda: HINT_OFFER_TEXT in voice.asked, "the fixed lines being prepared")
        time.sleep(0.05)
        interviewer.offer = True
        pause(rig, 2_000)
        assert frame(ws, "say")["text"] == HINT_OFFER_TEXT
        for _ in range(3):
            assert len(ws.receive()["bytes"]) == 4_800
    assert voice.asked.count(HINT_OFFER_TEXT) == 1


def test_a_line_whose_voice_fails_is_ended_as_played_for_as_long_as_its_text_takes(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, ["Who are the users?"], voice=DyingVoice())
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        # The browser reports nothing: the conductor ends the line itself.
        ended = logged(caplog, "voice line ended")
    # 18 characters at 14 a second, and the 10 ms of audio that did arrive.
    assert "reason=played played_ms=1285 audio_ms=10 audio_complete=True" in ended


def interviewer_said(rig: VoiceRig, sid: str) -> list[str]:
    return [e.text for e in rig.events(sid) if isinstance(e, Turn) and e.speaker == "interviewer"]


def line_sent(rig: VoiceRig, ws: WebSocketTestSession, seconds: int) -> dict[str, Any]:
    """Stay quiet until the interviewer speaks, and take in its line of this many seconds. The
    clock stops there, so a wait that starts once the audio is sent starts now."""
    for _ in range(20):
        if LINE in rig.voice.lines:
            break
        pause(rig, 500)
    say = frame(ws, "say")
    left = seconds * SPEAK_BYTES_PER_SECOND
    while left > 0:
        left -= len(ws.receive().get("bytes") or b"")
    time.sleep(0.05)
    settle(rig)
    return say


def test_a_line_whose_end_is_never_reported_gives_the_floor_back_after_5_s(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(
        tmp_path, [LINE, "How would you test it?"], voice=ScriptedVoice(seconds_per_line=3)
    )
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        say = line_sent(rig, ws, 3)
        talk(ws, "I would keep a version number.")
        # The line is 3 s long, so the floor comes back 8 s after its audio was sent.
        pause(rig, 7_000)
        settle(rig)
        assert interviewer_said(rig, sid) == []
        pause(rig, 4_000)
        eventually(lambda: "How would you test it?" in rig.voice.lines, "the next line")
        # Written in full: how much of it was heard is not known.
        assert interviewer_said(rig, sid) == [LINE]
        # A report that comes after all changes nothing.
        ws.send_json(
            {"type": "played", "utterance_id": say["utterance_id"], "ms": 3_000, "done": True}
        )
        time.sleep(0.05)
        settle(rig)
        assert interviewer_said(rig, sid) == [LINE]
    assert "utterance=" in logged(caplog, "voice playback not reported")


def test_a_line_whose_end_is_reported_in_time_ends_then_and_only_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, [LINE], voice=ScriptedVoice(seconds_per_line=3))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        say = line_sent(rig, ws, 3)
        pause(rig, 6_500)
        ws.send_json(
            {"type": "played", "utterance_id": say["utterance_id"], "ms": 3_000, "done": True}
        )
        eventually(lambda: interviewer_said(rig, sid) == [LINE], "the line being written")
        pause(rig, 3_000)
        settle(rig)
        assert interviewer_said(rig, sid) == [LINE]
    assert "reason=played played_ms=3000" in logged(caplog, "voice line ended")
    assert not any("not reported" in r.getMessage() for r in caplog.records)


class LateTurnEnd(ScriptedVoice):
    """Sends all of a line's audio at once and ends its turn only when ``go`` is set, as a live
    voice does about when the line has finished playing."""

    def __init__(self) -> None:
        super().__init__(seconds_per_line=3)
        self.go = threading.Event()

    async def speak(self, text: str) -> AsyncIterator[bytes]:
        async for chunk in super().speak(text):
            yield chunk
        while text == LINE and not self.go.is_set():
            await asyncio.sleep(0.01)


def test_the_wait_for_a_report_counts_from_the_last_audio_not_the_end_of_the_voices_turn(
    tmp_path: Path,
) -> None:
    voice = LateTurnEnd()
    rig = VoiceRig(tmp_path, [LINE], voice=voice)
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        line_sent(rig, ws, 3)
        pause(rig, 6_000)
        voice.go.set()
        time.sleep(0.05)
        settle(rig)
        assert interviewer_said(rig, sid) == []
        # 9 s after the last audio, and 3 s after the voice's turn ended.
        pause(rig, 3_000)
        eventually(lambda: interviewer_said(rig, sid) == [LINE], "the line being written")


def test_a_line_still_being_sent_is_not_taken_as_played(tmp_path: Path) -> None:
    rig = VoiceRig(tmp_path, [LINE], voice=StallingVoice(LINE))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        frame(ws, "say")
        pause(rig, 20_000)
        settle(rig)
        assert interviewer_said(rig, sid) == []


def test_a_line_talked_over_before_its_audio_is_all_there_is_timed_by_its_text(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, [LINE], voice=StallingVoice(LINE))
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        say = frame(ws, "say")
        while not ws.receive().get("bytes"):
            pass
        ws.send_json({"type": "talked_over", "utterance_id": say["utterance_id"], "ms": 1_000})
        ended = logged(caplog, "voice line ended")
    # 69 characters at 14 a second, so a second of it is 3 of its 15 words.
    assert len(LINE) == 69
    assert "audio_ms=4928 audio_complete=False words=15 kept=3" in ended


def heard_lines(caplog: pytest.LogCaptureFixture, sid: str) -> list[str]:
    """What the log says speech to text returned, without the session's ID."""
    start = f"speech heard session_id={sid} "
    lines = [r.getMessage() for r in caplog.records]
    return [line.removeprefix(start) for line in lines if line.startswith(start)]


def test_the_log_counts_the_words_speech_to_text_returned_and_holds_none(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, [LINE], speech=GatedSpeech())
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        ws.send_bytes(b"MID:Several agents")
        ws.send_bytes(b"MID:Several agents share")
        talk(ws, "Several agents share one case.")
        while not frame(ws, "caption")["final"]:
            pass
        for _ in range(200):
            if any(line.startswith("kind=final") for line in heard_lines(caplog, sid)):
                break
            time.sleep(0.01)
    lines = heard_lines(caplog, sid)
    # One line for the first interim of a passage, not one for each.
    assert [line for line in lines if "kind=interim" in line] == ["kind=interim words=2"]
    assert "kind=final words=5" in lines
    assert "kind=started words=0" in lines
    assert not any("agents" in r.getMessage() for r in caplog.records)


def test_words_dropped_as_the_interviewers_echo_are_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="interviewloop")
    rig = VoiceRig(tmp_path, [LINE])
    sid = rig.start()
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        pause(rig, 3_000)
        frame(ws, "say")
        talk(ws, LINE)
        ignored = logged(caplog, "speech ignored")
    assert ignored == f"speech ignored session_id={sid} reason=echo words=15"
    assert not any("users" in r.getMessage() for r in caplog.records)


class Recording:
    """Keeps the context it is handed and says nothing."""

    def __init__(self) -> None:
        self.replies: list[TurnContext] = []
        self.nudges: list[TurnContext] = []

    async def reply(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        self.replies.append(ctx)
        return
        yield  # pragma: no cover

    async def nudge(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        self.nudges.append(ctx)
        return
        yield  # pragma: no cover


def spoken_context(
    sid: str, logged: list[Stored], events: list[Stored], now_ms: int
) -> TurnContext:
    """What a spoken interview hands the interviewer. ``events`` may hold words not yet logged."""
    problem = PROBLEMS["shared-case"]
    return TurnContext(
        session_id=SessionId(sid),
        problem=problem,
        events=events,
        state=state_from_events(logged, problem, now_ms),
        mode="checked",
        elapsed_ms=now_ms,
        spoken=True,
    )


def test_the_context_of_a_spoken_reply_holds_the_words_not_yet_written(tmp_path: Path) -> None:
    interviewer = Recording()
    rig = VoiceRig(tmp_path, interviewer=interviewer)
    sid = rig.start()
    rig.clock.advance(90_000)
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        talk(ws, "Several agents share one case.")
        frame(ws, "caption")
        time.sleep(0.2)  # the words reach turn-taking before the silence begins
        logged = rig.store.read(SessionId(sid))
        rig.clock.advance(2_000)  # enough to draft, too short to write the turn
        eventually(lambda: bool(interviewer.replies), "a reply being drafted")
    turn = Turn(
        at_ms=92_000, speaker="candidate", text="Several agents share one case.", source="speech"
    )
    unwritten = Stored(seq=logged[-1].seq + 1, event=turn)
    assert interviewer.replies[0] == spoken_context(sid, logged, [*logged, unwritten], 92_000)


def test_the_context_of_a_spoken_nudge_holds_the_log(tmp_path: Path) -> None:
    interviewer = Recording()
    rig = VoiceRig(tmp_path, interviewer=interviewer, nudge_every_ms=500)
    sid = rig.start()
    rig.clock.advance(90_000)
    with rig.connect(sid) as ws:
        frame(ws, "ready")
        time.sleep(0.2)  # the connection has read its start time
        rig.clock.advance(500)
        eventually(lambda: bool(interviewer.nudges), "the interviewer being asked for a nudge")
    logged = rig.store.read(SessionId(sid))
    assert interviewer.nudges == [spoken_context(sid, logged, logged, 90_500)]
