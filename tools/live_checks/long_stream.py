"""One listening stream past the service's time limit, so it has to move to a new connection.

    uv run python tools/live_checks/long_stream.py --max-usd 0.50 [--minutes 12]

Speaks the lines of speech.py once, then feeds them into one open transcription, over and over, at
real speed. Passes when the stream moved at least once, nothing was marked [inaudible] and every
line was heard.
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
from interviewloop.speech.base import LISTEN_BYTES_PER_SECOND, Final, Transcription
from interviewloop.speech.factory import build_speech

PAUSE_S = 2.5
HEARD_SHARE = 0.8
INAUDIBLE = "[inaudible]"


class Moves(logging.Handler):
    """Counts the adapter's "speech connection moved" messages."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        self.count += record.getMessage().startswith("speech connection moved")


def heard_line(line: str, heard: str) -> bool:
    said = words(line)
    got = set(words(heard))
    return sum(w in got for w in said) >= HEARD_SHARE * len(said)


def verdict(missed: int, inaudible: int, moves: int) -> str:
    return "PASS" if moves >= 1 and not missed and not inaudible else "FAIL"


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
    moves = Moves()
    log = logging.getLogger("interviewloop.speech")
    log.addHandler(moves)
    log.setLevel(logging.INFO)
    finals: list[str] = []
    missed = fed = 0

    async with stt.open(VOCABULARY) as listening:

        async def read() -> None:
            async for event in listening.events():
                if isinstance(event, Final):
                    finals.append(event.text)

        reader = asyncio.create_task(read())
        started = time.perf_counter()
        while time.perf_counter() - started < args.minutes * 60:
            line, pcm = LINES[fed % len(LINES)], audio[fed % len(LINES)]
            before = len(finals)
            await _feed(listening, pcm)
            heard = " ".join(finals[before:])
            fed += 1
            if reader.done():
                reader.result()
            if not heard_line(line, heard):
                missed += 1
                at = round(time.perf_counter() - started)
                say(f"missed at {at}s moves={moves.count} line={line!r} heard={heard!r}")
        reader.cancel()
    inaudible = sum(t.count(INAUDIBLE) for t in finals)
    say("model:", SpeechSettings().speech_model, "minutes:", args.minutes, "lines fed:", fed)
    say("moves:", moves.count, "missed:", missed, "inaudible:", inaudible)
    say("spend usd:", round(guard.month_total_usd(), 4))
    say("result:", verdict(missed, inaudible, moves.count))
    sys.stdout.flush()


if __name__ == "__main__":
    asyncio.run(main())
