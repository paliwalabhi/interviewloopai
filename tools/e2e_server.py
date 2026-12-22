"""The real server with a scripted model, for the browser tests.

It runs the real session service, event store, interviewer, leak guard, stated-number check and
scoring job, behind the real routes, and serves the built web app. Only the model is scripted.
It makes no network call and needs no key, and it listens on 127.0.0.1 only.

    uv run python tools/e2e_server.py --port 8770

Test-only routes exist when ``--test-routes`` is set: ``POST /__test/advance`` moves the clock.
"""

import argparse
import itertools
import re
import sys
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict

from interviewloop.events import EventStore
from interviewloop.main import create_app
from interviewloop.models.base import Completion, InvalidModelOutput, ModelRequest, T, Usage
from interviewloop.server import ServerSetupError, build_parts, check_host
from interviewloop.session import Clock, FakeClock, SystemClock
from interviewloop.settings import InterviewSettings, ReplyMode
from interviewloop.speech.fake import ScriptedVoice, TextInSpeechToText

ROOT = Path(__file__).parents[1]
START_MS = 1_800_000_000_000

# Short and about the problem. None repeats a solution, a hint or a rubric line.
LINES = (
    "Which rule would you check first, and why?",
    "What would you do if the input were empty?",
    "How would you test that before you rely on it?",
    "Which part of that worries you most?",
    "What would you change if the load doubled?",
)
CANDIDATE_TURN = re.compile(r'<event seq="(\d+)" by="candidate" kind="turn">(.*?)</event>', re.S)
ANSWER_TURN = re.compile(r'<event by="candidate" kind="turn">(.*?)</event>', re.S)
QUOTE_WORDS = 6

ScoringMode = Literal["ok", "fail", "off"]


# What the fake server hears from a browser's fake microphone, one line for each burst of sound.
SPOKEN_LINES = (
    "Several agents share one case, and refunds move real money.",
    "I would keep a version number on each case and refuse a stale write.",
    "A refund carries a key, so a retry never pays twice.",
)


class ScriptedModel:
    """Answers every call from a rule. It is the interviewer, the number finder and the scorer."""

    spec = "scripted:e2e"

    def __init__(self, scoring: ScoringMode = "ok") -> None:
        self._lines = itertools.cycle(LINES)
        self._scoring = scoring

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        yield next(self._lines)

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        fields = schema.model_fields
        text = request.messages[-1].content
        answer: BaseModel | dict[str, object]
        if "signals" in fields:
            answer = self._findings(schema, text)
        elif "accepts" in fields:
            candidate = ANSWER_TURN.findall(text)
            last = candidate[-1] if candidate else ""
            answer = {"accepts": bool(re.search(r"\b(yes|yeah|sure|please)\b", last, re.I))}
        elif "stage" in fields:
            answer = {"stage": self._stage(text)}
        elif "assessment" in fields:  # the listener of a spoken interview
            answer = {
                "assessment": "on_track",
                "finished": True,
                "reason": "scripted",
                "redirect": "",
            }
        elif "give_hint" in fields:
            answer = {"give_hint": "asked for help in words: yes" in text}
        else:
            answer = {"numbers": []}
        value = schema.model_validate(answer)
        return Completion(
            value=value, usage=Usage(input_tokens=1, output_tokens=1), model="scripted-e2e"
        )

    def _stage(self, text: str) -> str:
        """The next stage when the candidate's last turn asks to move on, else the current one."""
        ids = re.findall(r"^- (\w+):", text, re.M)
        found = re.search(r"^Current stage: (\w+)$", text, re.M)
        if found is None:
            raise InvalidModelOutput("scripted stage call had no current stage")
        current = str(found[1])
        turns = ANSWER_TURN.findall(text)
        index = ids.index(current)
        if turns and "move on" in turns[-1].lower() and index + 1 < len(ids):
            return str(ids[index + 1])
        return current

    def _findings(self, schema: type[T], text: str) -> dict[str, object]:
        """Every second signal is present, with a quote copied from a candidate turn. The rest are
        absent with a reason. A quote is always text the candidate wrote, so it opens its event."""
        if self._scoring == "fail":
            raise InvalidModelOutput("scripted failure", ("signals: scripted failure",))
        turns = [(int(seq), body) for seq, body in CANDIDATE_TURN.findall(text) if body.strip()]
        signals = schema.model_fields["signals"].annotation
        names = list(signals.model_fields) if signals is not None else []
        out: dict[str, object] = {}
        strengths: list[dict[str, object]] = []
        for index, name in enumerate(names):
            if turns and index % 2 == 0:
                seq, body = turns[index // 2 % len(turns)]
                quote = " ".join(body.split()[:QUOTE_WORDS])
                out[name] = {
                    "answer": "present",
                    "evidence": [{"seq": seq, "quote": quote}],
                    "reason": "",
                }
            else:
                out[name] = {"answer": "absent", "evidence": [], "reason": "not shown"}
        if turns:
            seq, body = turns[0]
            quote = " ".join(body.split()[:QUOTE_WORDS])
            strengths.append(
                {"text": "Opened with a question", "evidence": [{"seq": seq, "quote": quote}]}
            )
        return {"signals": out, "unscored_strengths": strengths}


class Advance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minutes: float


def build_app(
    *,
    clock: Clock,
    db_path: Path,
    reply_mode: ReplyMode = "checked",
    scoring: ScoringMode = "ok",
    test_routes: bool = False,
    web_dir: Path | None = None,
) -> FastAPI:
    model = ScriptedModel(scoring)

    @asynccontextmanager
    async def source(spec: str) -> AsyncIterator[ScriptedModel]:
        yield model

    settings = InterviewSettings(_env_file=None, reply_mode=reply_mode)
    parts = build_parts(
        model,
        problems_dir=ROOT / "content" / "problems",
        store=EventStore(db_path),
        clock=clock,
        settings=settings,
        db_path=db_path,
        scoring_source=source,
        scoring_model=model.spec,
        # Spoken interviews with scripted speech: the browser sends b"SAY:" and the words.
        voice_provider=model,
        # A browser with a fake microphone sends sound, and each burst is heard as the next line.
        speech=(TextInSpeechToText(lines=SPOKEN_LINES), ScriptedVoice(seconds_per_line=0.5)),
    )
    if scoring == "off":
        parts = replace(parts, scoring=None)
    app = create_app(parts, web_dir)
    if test_routes:
        if not isinstance(clock, FakeClock):
            raise ServerSetupError("test routes need a fake clock")
        fake = clock

        @app.post("/__test/advance")
        def advance(body: Advance) -> dict[str, int]:
            fake.advance_minutes(body.minutes)
            return {"now_ms": fake.now_ms()}

        # The web app is mounted at "/" and would answer first.
        app.router.routes.insert(0, app.router.routes.pop())
    return app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The real server with a scripted model")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--host", default="127.0.0.1", help="only 127.0.0.1 is allowed")
    parser.add_argument("--web-dir", type=Path, default=ROOT / "web" / "dist")
    parser.add_argument("--db", type=Path, default=None, help="default: a new temporary file")
    parser.add_argument("--reply-mode", choices=("checked", "streamed"), default="checked")
    parser.add_argument("--scoring", choices=("ok", "fail", "off"), default="ok")
    parser.add_argument("--test-routes", action="store_true", help="add POST /__test/advance")
    args = parser.parse_args(argv)
    try:
        host = check_host(args.host)
        db = args.db or Path(tempfile.mkdtemp(prefix="interviewloop-e2e-")) / "events.db"
        clock: Clock = FakeClock(START_MS) if args.test_routes else SystemClock()
        app = build_app(
            clock=clock,
            db_path=db,
            reply_mode=args.reply_mode,
            scoring=args.scoring,
            test_routes=args.test_routes,
            web_dir=args.web_dir if args.web_dir.is_dir() else None,
        )
    except ServerSetupError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write(
        f"e2e server at http://{host}:{args.port} (scripted model, scoring {args.scoring})\n"
    )
    sys.stdout.flush()
    uvicorn.run(app, host=host, port=args.port, log_level="warning", access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
