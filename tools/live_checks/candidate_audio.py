"""The microphone file for the voice delay test: 20 computer-read answers with quiet between.

    uv run python tools/live_checks/candidate_audio.py --max-usd 0.50

The voice delay test (web/e2e/voice-delay.spec.ts) feeds the file to the browser.
"""

import asyncio
import wave
from pathlib import Path

import budget
from speech import say, speak_line

from interviewloop.models.factory import new_guard
from interviewloop.settings import Settings, SpeechSettings
from interviewloop.speech.base import SPEAK_RATE
from interviewloop.speech.factory import build_speech

OUT = budget.SPEND_DIR / "candidate.wav"
QUIET_S = 12.0
ANSWERS = [
    "Several agents share one case, and they must not overwrite each other.",
    "How many cases a day should I plan for?",
    "I will assume seventy thousand cases a day, about one each second.",
    "The customer should see a first reply within five seconds.",
    "I would put a queue in front of a pool of workers.",
    "The case state lives in one database with a version number.",
    "A stale write is rejected and the worker reads the case again.",
    "Does the refund need a human to approve it?",
    "The billing agent writes an intent with an idempotency key.",
    "A separate service executes each payment exactly once.",
    "If the payment call times out, we check its status before retrying.",
    "After three failures the message goes to a dead letter queue.",
    "For answers I would use retrieval over the policy documents.",
    "A reranker picks the best five chunks for the prompt.",
    "I would keep two hundred labelled cases as an evaluation set.",
    "We track latency, cost per case and refund accuracy.",
    "A guardrail blocks any promise of money before the payment is confirmed.",
    "I would roll out to five percent of traffic first.",
    "There is a switch that turns the whole thing off.",
    "I think that covers the design. What would you like to go into?",
]


def join(clips: list[bytes], quiet_s: float = QUIET_S, rate: int = SPEAK_RATE) -> bytes:
    """The clips with quiet after each, so the interviewer can answer."""
    quiet = b"\x00\x00" * int(quiet_s * rate)
    return b"".join(clip + quiet for clip in clips)


async def main() -> None:
    parser = budget.parser("candidate audio")
    args = parser.parse_args()
    guard = budget.run_guard(args.max_usd, args.spend_file, new_guard(Settings()))
    _, voice = build_speech(SpeechSettings(), guard)
    clips = []
    for answer in ANSWERS:
        spoken = await speak_line(voice, answer)
        if spoken.overran or not spoken.audio:
            raise SystemExit(f"the voice did not read {answer!r}")
        clips.append(spoken.audio)
    aclose = getattr(voice, "aclose", None)
    if aclose is not None:
        await aclose()
    Path(OUT).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SPEAK_RATE)
        out.writeframes(join(clips))
    say("wrote", OUT, "answers:", len(clips))


if __name__ == "__main__":
    asyncio.run(main())
