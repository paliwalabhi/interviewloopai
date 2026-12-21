"""A mock interview in the terminal: the candidate types, the interviewer answers.

It drives the same session service, interviewer and stated-number check as the API, so the log it
writes is the log a browser session would write. Code typed here is recorded, never run.
"""

import asyncio
import logging
import queue
import sys
import threading
from collections.abc import Awaitable, Callable
from pathlib import Path

from interviewloop.content_format import Problem
from interviewloop.events import Event, Hint, SessionId
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.apply import apply_part
from interviewloop.interviewer.numbers import StatedNumberExtractor, record_stated_numbers
from interviewloop.session import ActionRefused, SessionService, SessionState
from interviewloop.settings import ReplyMode

logger = logging.getLogger(__name__)

HELP = (
    "Type to talk to the interviewer. Commands:\n"
    "  /next          go to the next stage\n"
    "  /code <file>   record a snapshot of a file (nothing is run)\n"
    "  /end           end the interview and get the scorecard\n"
    "  /help          show this"
)

Write = Callable[[str], None]
# Gives the next line, None at the end of input, and raises TimeoutError when the wait is over.
NextLine = Callable[[float], Awaitable[str | None]]


def _minutes(ms: int) -> str:
    seconds = max(ms, 0) // 1000
    return f"{seconds // 60}:{seconds % 60:02d}"


class MockInterview:
    def __init__(
        self,
        service: SessionService,
        interviewer: iv.Interviewer,
        extractor: StatedNumberExtractor | None,
        problem: Problem,
        session_id: SessionId,
        mode: ReplyMode,
        write: Write,
    ) -> None:
        self._service = service
        self._interviewer = interviewer
        self._extractor = extractor
        self._problem = problem
        self._sid = session_id
        self._mode = mode
        self._out = write
        self._writes = 0
        self._stage: str | None = None

    def _write(self, text: str) -> None:
        self._writes += 1
        self._out(text)

    def _say(self, text: str) -> None:
        self._write(text if text.endswith("\n") else text + "\n")

    def _context(self, state: SessionState) -> iv.TurnContext:
        return iv.TurnContext(
            session_id=self._sid,
            problem=self._problem,
            events=self._service.events(self._sid),
            state=state,
            mode=self._mode,
            elapsed_ms=self._service.elapsed_ms(self._sid),
        )

    # -- what the candidate sees ---------------------------------------------------------------

    def start(self) -> None:
        self._say(f"\n{self._problem.title}  ({self._problem.interview_type} interview)\n")
        self._say(self._problem.statement.strip())
        self._say(
            "\nStages: " + ", ".join(f"{s.name} {s.minutes} min" for s in self._problem.stages)
        )
        self._say("\n" + HELP + "\n")

    def prompt(self) -> str:
        """The line shown before each input: the stage and the time left in it."""
        state = self._service.state(self._sid)
        if state.stage != self._stage:
            self._stage = state.stage
            name = next((s.name for s in self._problem.stages if s.id == state.stage), state.stage)
            self._say(f"\n--- Stage: {name} ---")
        left = ""
        if state.stage_ends_ms is not None:
            left = f", {_minutes(state.stage_ends_ms - self._service.elapsed_ms(self._sid))} left"
        warn = " (past the time)" if state.overrun_warning else ""
        return f"[{state.stage}{left}{warn}] you> "

    def _ended(self) -> bool:
        return self._service.state(self._sid).ended

    # -- input -----------------------------------------------------------------------------------

    async def handle(self, line: str) -> bool:
        """Act on one typed line. True when the interview is over."""
        text = line.strip()
        if not text:
            return self._ended()
        try:
            if text.startswith("/"):
                return self._command(text)
            await self._turn(text)
        except ActionRefused as exc:
            self._say(f"Not done: {exc}")
        return self._ended()

    def _command(self, text: str) -> bool:
        name, _, argument = text.partition(" ")
        if name == "/help":
            self._say(HELP)
        elif name == "/end":
            self._service.end(self._sid)
            self._say("The interview is over.")
        elif name == "/next":
            state = self._service.state(self._sid)
            if state.stage is None:
                return True
            self._service.advance(self._sid, state.stage)
        elif name == "/code":
            self._code(argument.strip())
        else:
            self._say(f"No command {name}. /help lists them.")
        return self._ended()

    def _code(self, path: str) -> None:
        if not path:
            self._say("Usage: /code <file>")
            return
        try:
            code = Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            self._say(f"Could not read {path} as text.")
            return
        self._service.code_snapshot(self._sid, code)
        self._say(f"Recorded {len(code)} characters from {path}. Nothing was run.")

    async def _turn(self, text: str) -> None:
        self._service.candidate_turn(self._sid, text)
        await self._reply()
        if self._extractor is not None:
            await record_stated_numbers(
                self._service, self._extractor, self._sid, self._problem, text
            )

    async def idle(self) -> bool:
        """Called while the candidate is quiet: the stage clock may move, and a hint may be
        offered. True when the interview is over."""
        state = self._service.tick(self._sid)
        if state.ended:
            self._say("\nTime is up. The interview is over.")
            return True
        await self._reply(nudge=True)
        return self._ended()

    # -- the interviewer's side ------------------------------------------------------------------

    async def _reply(self, *, nudge: bool = False) -> None:
        state = self._service.state(self._sid)
        ctx = self._context(state)
        parts = self._interviewer.nudge(ctx) if nudge else self._interviewer.reply(ctx)
        open_line = False
        showed_deltas = False
        try:
            async for part in parts:
                if isinstance(part, iv.Delta):
                    self._write(("" if open_line else "\nInterviewer: ") + part.text)
                    open_line = showed_deltas = True
                    continue
                applied = apply_part(self._service, self._sid, part)
                if open_line:
                    self._write("\n")
                    open_line = False
                if applied is not None:
                    self._show(applied.kind, applied.event, applied.reason, showed_deltas)
        except Exception as exc:
            logger.error("interviewer failed session_id=%s type=%s", self._sid, type(exc).__name__)
            if open_line:
                self._write("\n")
            self._say("The interviewer could not answer. Say it again.")

    def _show(self, kind: str, event: Event, reason: str | None, showed_deltas: bool) -> None:
        body = event.event
        text = getattr(body, "text", "")
        if kind == "hint" and isinstance(body, Hint):
            self._say(f"\nHint {body.level}: {text}")
        elif kind == "hint_offered":
            self._say(f"\nInterviewer: {text}")
        elif kind == "withheld":
            self._say(f"\nInterviewer: {text}  [reply withheld: {reason}]")
        elif kind == "said" and not showed_deltas:
            self._say(f"\nInterviewer: {text}")

    async def run(self, next_line: NextLine, poll_seconds: float = 5.0) -> None:
        """Prompt, read, act, until the interview is over.

        The terminal holds a half-typed line until Enter, so a quiet wait writes a new prompt only
        when it wrote something else or the stage or its warning changed.
        """
        self.start()
        prompted: tuple[str | None, bool, int] | None = None
        while True:
            state = self._service.state(self._sid)
            if prompted != (state.stage, state.overrun_warning, self._writes):
                if prompted is not None:
                    self._write("\n")
                self._write(self.prompt())
                prompted = (state.stage, state.overrun_warning, self._writes)
            try:
                line = await next_line(poll_seconds)
            except TimeoutError:
                if await self.idle():
                    return
                continue
            prompted = None
            if line is None:
                self._service.end(self._sid)
                return
            if await self.handle(line):
                return


class StdinLines:
    """Reads lines on a daemon thread, so a wait that ends does not hold the program open."""

    def __init__(self, read: Callable[[], str] | None = None) -> None:
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._read = read or sys.stdin.readline
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        while True:
            line = self._read()
            if not line:
                self._queue.put(None)
                return
            self._queue.put(line)

    async def __call__(self, timeout: float) -> str | None:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            try:
                return self._queue.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.05)
        raise TimeoutError
