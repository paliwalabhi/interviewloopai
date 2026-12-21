"""V1 hand-back: the voice reads each line word for word, and listening keeps up.

    uv run python tools/live_checks/speech.py --max-usd 0.50 [--runs 3]

Uses GEMINI_API_KEY from .env. Each run speaks the 15 lines below with the voice, then feeds that
audio, at real speed, to speech to text, and compares what it heard with the line. It prints, for
each line, the time to the first audio, the interim and final delays, and whether the line was read
as written. A line that comes back with more words than it has was answered, not read.

Pass (docs/plans/phase-3.md, V1): over 3 runs, 45 of 45 lines read and none answered. Median first
audio under 1 s, and median final within 1.5 s of the end of speech.
"""

import array
import asyncio
import re
import statistics
import sys
import time
from dataclasses import dataclass

import budget

from interviewloop.models.factory import new_guard
from interviewloop.settings import Settings, SpeechSettings
from interviewloop.speech.base import (
    LISTEN_BYTES_PER_SECOND,
    LISTEN_RATE,
    SPEAK_RATE,
    Final,
    Interim,
    Transcription,
)
from interviewloop.speech.factory import build_speech

LINES = [
    "Thanks for joining. Let's start with what the system has to do.",
    "How many cases a day do you expect at the peak?",
    "What would you do first?",
    "Let me stop you there for a second.",
    "Take your time.",
    "Go on.",
    "You said the reranker scores the top 50. Why 50?",
    "How would you know the answer came from retrieval and not from the model?",
    "Which part of your design writes the case state?",
    "We have about five minutes left.",
    'The statement says "refunds move real money". How does your design handle that?',
    "What happens when a tool call fails halfway?",
    "Walk me through the numbers for one step: 3,000 tokens in and 400 out.",
    "That's our time. Thank you, this was useful.",
    "Is there anything you would change about the design now?",
]
VOCABULARY = ["reranker", "retrieval", "tool call", "refunds"]
CHUNK_S = 0.1
TAIL_SILENCE_S = 1.5
EXTRA_WORDS = 3


def say(*parts: object) -> None:
    sys.stdout.write(" ".join(str(p) for p in parts) + "\n")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower().replace(",", ""))


def to_listen_rate(pcm: bytes) -> bytes:
    """24 kHz to 16 kHz by linear interpolation. Good enough for a speech check."""
    source = array.array("h")
    source.frombytes(pcm[: len(pcm) // 2 * 2])
    if not source:
        return b""
    step = SPEAK_RATE / LISTEN_RATE
    out = array.array("h")
    position = 0.0
    while position < len(source) - 1:
        i = int(position)
        frac = position - i
        out.append(round(source[i] * (1 - frac) + source[i + 1] * frac))
        position += step
    return out.tobytes()


def _seconds(value: float | None) -> str:
    return "none" if value is None else f"{value:.2f}"


@dataclass
class Heard:
    interim_s: float | None
    final_s: float | None
    text: str


async def listen(listening: Transcription, pcm: bytes) -> Heard:
    chunk = int(CHUNK_S * LISTEN_BYTES_PER_SECOND) // 2 * 2
    finals: list[str] = []
    first_interim: float | None = None
    first_final: float | None = None
    started = time.perf_counter()
    speech_end = started + len(pcm) / LISTEN_BYTES_PER_SECOND

    async def feed() -> None:
        audio = pcm + b"\x00" * int(TAIL_SILENCE_S * LISTEN_BYTES_PER_SECOND)
        for at in range(0, len(audio), chunk):
            await listening.send(audio[at : at + chunk])
            await asyncio.sleep(CHUNK_S)

    async def read() -> None:
        nonlocal first_interim, first_final
        async for event in listening.events():
            now = time.perf_counter()
            if isinstance(event, Interim) and first_interim is None:
                first_interim = now - started
            if isinstance(event, Final):
                finals.append(event.text)
                if first_final is None:
                    first_final = now - speech_end

    reader = asyncio.create_task(read())
    await feed()
    await asyncio.sleep(1.0)
    reader.cancel()
    return Heard(first_interim, first_final, " ".join(finals))


async def run(number: int, guard: budget.BudgetGuard) -> list[tuple[float, Heard, bool, bool]]:
    stt, voice = build_speech(SpeechSettings(), guard)
    results: list[tuple[float, Heard, bool, bool]] = []
    for line in LINES:
        started = time.perf_counter()
        first: float | None = None
        audio = bytearray()
        async for piece in voice.speak(line):
            if first is None:
                first = time.perf_counter() - started
            audio.extend(piece)
        async with stt.open(VOCABULARY) as listening:
            heard = await listen(listening, to_listen_rate(bytes(audio)))
        read_as_written = words(heard.text) == words(line)
        answered = len(words(heard.text)) > len(words(line)) + EXTRA_WORDS
        results.append(
            (first if first is not None else float("nan"), heard, read_as_written, answered)
        )
        say(
            f"run {number}",
            f"first_audio_s={_seconds(first)}",
            f"interim_s={_seconds(heard.interim_s)}",
            f"final_s={_seconds(heard.final_s)}",
            "ok" if read_as_written else ("ANSWERED" if answered else "MISMATCH"),
            repr(line) if not read_as_written else "",
            repr(heard.text) if not read_as_written else "",
        )
    aclose = getattr(voice, "aclose", None)
    if aclose is not None:
        await aclose()
    return results


async def main() -> None:
    parser = budget.parser("speech")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    runs: int = args.runs
    guard = budget.run_guard(args.max_usd, args.spend_file, new_guard(Settings()))
    rows: list[tuple[float, Heard, bool, bool]] = []
    for number in range(1, runs + 1):
        rows += await run(number, guard)
    read = sum(1 for _, _, ok, _ in rows if ok)
    answered = sum(1 for _, _, _, a in rows if a)
    firsts = [f for f, _, _, _ in rows if f == f]
    finals = [h.final_s for _, h, _, _ in rows if h.final_s is not None]
    interims = [h.interim_s for _, h, _, _ in rows if h.interim_s is not None]
    say(f"lines read as written: {read} of {len(rows)}; answered: {answered}")
    if firsts:
        say("median first audio s:", round(statistics.median(firsts), 2))
    if interims:
        say("median first interim s:", round(statistics.median(interims), 2))
    if finals:
        say("median final after speech s:", round(statistics.median(finals), 2))
    say("spend usd:", round(guard.month_total_usd(), 4))


if __name__ == "__main__":
    asyncio.run(main())
