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
import wave
from dataclasses import dataclass
from pathlib import Path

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
    Voice,
    VoiceOverrun,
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
FIRST_AUDIO_BAR_S = 1.0
FINAL_BAR_S = 1.5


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
    last_final: float | None = None
    started = time.perf_counter()
    speech_end = started + len(pcm) / LISTEN_BYTES_PER_SECOND

    async def feed() -> None:
        audio = pcm + b"\x00" * int(TAIL_SILENCE_S * LISTEN_BYTES_PER_SECOND)
        for at in range(0, len(audio), chunk):
            await listening.send(audio[at : at + chunk])
            await asyncio.sleep(CHUNK_S)

    async def read() -> None:
        nonlocal first_interim, last_final
        async for event in listening.events():
            now = time.perf_counter()
            if isinstance(event, Interim) and first_interim is None:
                first_interim = now - started
            if isinstance(event, Final):
                finals.append(event.text)
                last_final = now - speech_end

    reader = asyncio.create_task(read())
    await feed()
    await asyncio.sleep(1.0)
    reader.cancel()
    return Heard(first_interim, last_final, " ".join(finals))


@dataclass(frozen=True)
class Spoken:
    first_s: float | None
    audio: bytes
    overran: bool


async def speak_line(voice: Voice, line: str) -> Spoken:
    """One line from the voice. An overrun is a result to count, not a crash."""
    started = time.perf_counter()
    first: float | None = None
    audio = bytearray()
    overran = False
    try:
        async for piece in voice.speak(line):
            if first is None:
                first = time.perf_counter() - started
            audio.extend(piece)
    except VoiceOverrun:
        overran = True
    return Spoken(first, bytes(audio), overran)


@dataclass(frozen=True)
class Row:
    first_s: float | None
    final_s: float | None
    interim_s: float | None
    read: bool
    answered: bool
    overran: bool


def _median(values: list[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return statistics.median(known) if known else None


def verdict(rows: list[Row], expected: int) -> str:
    first = _median([r.first_s for r in rows])
    final = _median([r.final_s for r in rows])
    ok = (
        len(rows) == expected
        and all(r.read and not r.answered and not r.overran for r in rows)
        and all(r.first_s is not None and r.final_s is not None for r in rows)
        and first is not None
        and first < FIRST_AUDIO_BAR_S
        and final is not None
        and final <= FINAL_BAR_S
    )
    return "PASS" if ok else "FAIL"


def save_wav(path: Path, pcm: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SPEAK_RATE)
        out.writeframes(pcm)


async def run(number: int, guard: budget.BudgetGuard) -> list[Row]:
    stt, voice = build_speech(SpeechSettings(), guard)
    rows: list[Row] = []
    for index, line in enumerate(LINES, start=1):
        spoken = await speak_line(voice, line)
        async with stt.open(VOCABULARY) as listening:
            heard = await listen(listening, to_listen_rate(spoken.audio))
        row = Row(
            first_s=spoken.first_s,
            final_s=heard.final_s,
            interim_s=heard.interim_s,
            read=words(heard.text) == words(line),
            answered=len(words(heard.text)) > len(words(line)) + EXTRA_WORDS,
            overran=spoken.overran,
        )
        rows.append(row)
        kept = ""
        if not row.read or row.overran:
            path = budget.SPEND_DIR / "speech-audio" / f"run{number}-line{index}.wav"
            save_wav(path, spoken.audio)
            kept = f"{line!r} heard {heard.text!r} audio={path}"
        say(
            f"run {number}",
            f"first_audio_s={_seconds(row.first_s)}",
            f"interim_s={_seconds(row.interim_s)}",
            f"final_s={_seconds(row.final_s)}",
            "OVERRUN" if row.overran else "",
            "ok" if row.read else ("ANSWERED" if row.answered else "MISMATCH"),
            kept,
        )
    aclose = getattr(voice, "aclose", None)
    if aclose is not None:
        await aclose()
    return rows


async def main() -> None:
    parser = budget.parser("speech")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    runs: int = args.runs
    guard = budget.run_guard(args.max_usd, args.spend_file, new_guard(Settings()))
    rows: list[Row] = []
    for number in range(1, runs + 1):
        rows += await run(number, guard)
    settings = SpeechSettings()
    say("models:", settings.speech_model, settings.voice_model, "lines:", len(rows))
    say(f"lines read as written: {sum(r.read for r in rows)} of {len(rows)}")
    say("answered:", sum(r.answered for r in rows), "overruns:", sum(r.overran for r in rows))
    say("median first audio s:", _seconds(_median([r.first_s for r in rows])))
    say("median first interim s:", _seconds(_median([r.interim_s for r in rows])))
    say("median final after speech s:", _seconds(_median([r.final_s for r in rows])))
    say("spend usd:", round(guard.month_total_usd(), 4))
    say("result:", verdict(rows, runs * len(LINES)))


if __name__ == "__main__":
    asyncio.run(main())
