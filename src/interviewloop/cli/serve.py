"""``interviewloop serve`` (``docs/cli.md``)."""

import argparse
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import (
    AsyncExitStack,
    asynccontextmanager,
    contextmanager,
)
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from interviewloop.cli.common import Connect, _complain, _db_path, _load, _say
from interviewloop.evaluator.job import ProviderSource
from interviewloop.events import EventStore
from interviewloop.main import create_app
from interviewloop.models.base import MissingKeyError, Provider, parse_spec
from interviewloop.server import ServerSetupError, build_parts, check_host
from interviewloop.session import Clock
from interviewloop.settings import InterviewSettings, Settings, SpeechSettings
from interviewloop.speech.base import SpeechToText, Voice

LOG_NAME = "interviewloop.log"
LOG_BYTES = 5_000_000


RunServer = Callable[[FastAPI, str, int], Awaitable[None]]
# Builds speech to text and the voice, or raises MissingKeyError when it cannot.
SpeechSource = Callable[[], tuple[SpeechToText, Voice]]


async def _run_uvicorn(app: FastAPI, host: str, port: int) -> None:
    config = uvicorn.Config(app, host=host, port=port, log_level="info", access_log=False)
    await uvicorn.Server(config).serve()


def _providers(connect: Connect) -> ProviderSource:
    """What the scoring job needs from `connect`: a provider, for the length of one evaluation."""

    @asynccontextmanager
    async def source(spec: str) -> AsyncIterator[Provider]:
        async with connect(spec) as connection:
            yield connection.provider

    return source


async def _voice(
    stack: AsyncExitStack, connect: Connect, speech: SpeechSource, settings: SpeechSettings
) -> tuple[Provider | None, tuple[SpeechToText, Voice] | None, str]:
    """The voice interviewer's provider and the speech parts, or why spoken interviews are off."""
    spec = settings.voice_interview_model
    try:
        parse_spec(spec)
        parts = speech()
        connection = await stack.enter_async_context(connect(spec))
    except (MissingKeyError, ValueError) as exc:
        return None, None, f"Spoken interviews are off: {exc}."
    return connection.provider, parts, f"Spoken interviews on, with model {spec}."


async def _serve(
    args: argparse.Namespace,
    connect: Connect,
    run_server: RunServer,
    clock: Clock,
    speech: SpeechSource,
) -> int:
    try:
        host = check_host(args.host)
        settings = _load(Settings)
        speech_settings = _load(SpeechSettings)
        spec = args.model or settings.interviewer_model
        parse_spec(spec)
        parse_spec(settings.evaluator_model)
    except (ServerSetupError, ValueError) as exc:
        _complain(str(exc))
        return 1
    async with AsyncExitStack() as stack:
        connection = await stack.enter_async_context(connect(spec))
        voice_provider, speech_parts, voice_line = await _voice(
            stack, connect, speech, speech_settings
        )
        try:
            parts = build_parts(
                connection.provider,
                problems_dir=args.problems_dir,
                store=EventStore(_db_path(args.db)),
                clock=clock,
                settings=_load(InterviewSettings),
                db_path=_db_path(args.db),
                scoring_source=_providers(connect),
                scoring_model=settings.evaluator_model,
                voice_provider=voice_provider,
                speech=speech_parts,
                voice_origins=speech_settings.voice_origins,
            )
        except ServerSetupError as exc:
            _complain(str(exc))
            return 1
        app = create_app(parts, args.web_dir)
        built = (
            "serving the web app"
            if args.web_dir.is_dir()
            else (f"no web app at {args.web_dir}, so only the API (run scripts/task.sh build)")
        )
        _say(f"InterviewLoop at http://{host}:{args.port} ({built}).")
        _say(f"Interviewer model {spec}. Scoring model {settings.evaluator_model}.")
        _say(voice_line)
        with _logging_to(_db_path(args.db).with_name(LOG_NAME)):
            await run_server(app, host, args.port)
    return 0


@contextmanager
def _logging_to(path: Path) -> Iterator[None]:
    """The app's own log lines, from INFO up, on the terminal and in ``path``."""
    app_log = logging.getLogger("interviewloop")
    handlers: list[logging.Handler] = [
        logging.StreamHandler(),
        RotatingFileHandler(path, maxBytes=LOG_BYTES, backupCount=1, encoding="utf-8"),
    ]
    level = app_log.level
    app_log.setLevel(logging.INFO)
    for handler in handlers:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        app_log.addHandler(handler)
    try:
        yield
    finally:
        app_log.setLevel(level)
        for handler in handlers:
            app_log.removeHandler(handler)
            handler.close()
