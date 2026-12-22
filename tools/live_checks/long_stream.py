"""One listening stream past the service's time limit, so it has to move to a new connection.

    uv run python tools/live_checks/long_stream.py --max-usd 0.50 [--minutes 12]

Speaks the lines of speech.py once, then feeds them into one open transcription, over and over, at
real speed. Passes when the stream moved at least once, nothing was marked [inaudible] and every
line was heard. A missed line is reported as late (a final came in a later window), no final (only
interim text had it) or lost.
"""

import asyncio
import logging
import sys
import time

import budget
from speech import (
    CHUNK_S,
    LINES,
    VOCABULARY,
    say,
    speak_line,
    to_listen_rate,
    words,
)

from interviewloop.models.factory import new_guard
from interviewloop.settings import Settings, SpeechSettings
from interviewloop.speech.base import (
    LISTEN_BYTES_PER_SECOND,
    Final,
    Interim,
    SpeechError,
    Transcription,
)
from interviewloop.speech.factory import build_speech

PAUSE_S = 2.5
HEARD_SHARE = 0.8
INAUDIBLE = "[inaudible]"
# A final for a line can still arrive while the next two are being fed.
LATE_WINDOWS = 2


class ConnectionLog(logging.Handler):
    """What the adapter logs about its connections: moves, and drops with their close code."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.moves = 0
        self.dropped: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        self.moves += message.startswith("speech connection moved")
        if message.startswith("speech connection dropped code="):
            self.dropped.append(message.partition("=")[2])


def heard_line(line: str, heard: str) -> bool:
    said = words(line)
    got = set(words(heard))
    return sum(w in got for w in said) >= HEARD_SHARE * len(said)


def kind_of_miss(line: str, later: str, interim: str) -> str:
    if heard_line(line, later):
        return "late"
    return "no final" if heard_line(line, interim) else "lost"


def verdict(missed: int, inaudible: int, moves: int, dropped: int = 0) -> str:
    return "PASS" if moves >= 1 and not (missed or inaudible or dropped) else "FAIL"


async def _feed(listening: Transcription, pcm: bytes) -> None:
    chunk = int(CHUNK_S * LISTEN_BYTES_PER_SECOND) // 2 * 2
    audio = pcm + b"\x00" * int(PAUSE_S * LISTEN_BYTES_PER_SECOND)
    for at in range(0, len(audio), chunk):
        await listening.send(audio[at : at + chunk])
        await asyncio.sleep(CHUNK_S)


async def main() -> None:
    parser = budget.parser("long stream")
    parser.add_argument("--minutes", type=float, default=12.0)
    args = parser.parse_args()
    guard = budget.run_guard(args.max_usd, args.spend_file, new_guard(Settings()))
    stt, voice = build_speech(SpeechSettings(), guard)
    audio = [to_listen_rate((await speak_line(voice, line)).audio) for line in LINES]
    aclose = getattr(voice, "aclose", None)
    if aclose is not None:
        await aclose()
    connections = ConnectionLog()
    log = logging.getLogger("interviewloop.speech")
    log.addHandler(connections)
    log.setLevel(logging.INFO)
    finals: list[str] = []
    interims: list[str] = []
    # For each line fed: the line, when, what was heard in its window and the interim text then.
    windows: list[tuple[str, int, str, str]] = []

    async with stt.open(VOCABULARY) as listening:
        started = time.perf_counter()

        async def read() -> None:
            async for event in listening.events():
                if isinstance(event, Final):
                    finals.append(event.text)
                    say(f"final at {time.perf_counter() - started:.1f}s {event.text!r}")
                elif isinstance(event, Interim):
                    interims.append(event.text)

        reader = asyncio.create_task(read())
        stopped: SpeechError | None = None
        while time.perf_counter() - started < args.minutes * 60:
            line, pcm = LINES[len(windows) % len(LINES)], audio[len(windows) % len(LINES)]
            before, seen = len(finals), len(interims)
            at = round(time.perf_counter() - started)
            try:
                await _feed(listening, pcm)
                if reader.done():
                    reader.result()
            except SpeechError as exc:
                stopped = exc
                break
            windows.append((line, at, " ".join(finals[before:]), " ".join(interims[seen:])))
            if not heard_line(line, windows[-1][2]):
                say(f"not heard in its window at {at}s moves={connections.moves} line={line!r}")
        if stopped is None:
            for _ in range(LATE_WINDOWS):
                await _feed(listening, b"")
        else:
            at = round(time.perf_counter() - started)
            say(f"speech stopped at {at}s: {stopped} close_codes={connections.dropped}")
        reader.cancel()
    missed = 0
    for index, (line, at, heard, interim) in enumerate(windows):
        if heard_line(line, heard):
            continue
        missed += 1
        later = " ".join(w[2] for w in windows[index + 1 : index + 1 + LATE_WINDOWS])
        if index >= len(windows) - LATE_WINDOWS:
            later = " ".join([later, *finals[-LATE_WINDOWS:]])
        say(f"miss at {at}s: {kind_of_miss(line, later, interim)} line={line!r}")
    inaudible = sum(t.count(INAUDIBLE) for t in finals)
    say(
        "model:",
        SpeechSettings().speech_model,
        "minutes:",
        args.minutes,
        "lines fed:",
        len(windows),
    )
    say("moves:", connections.moves, "missed:", missed, "inaudible:", inaudible)
    say("spend usd:", round(guard.month_total_usd(), 4))
    say("result:", verdict(missed, inaudible, connections.moves, int(stopped is not None)))
    sys.stdout.flush()


if __name__ == "__main__":
    asyncio.run(main())
