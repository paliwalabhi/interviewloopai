"""Build the pieces of the running server from the content folder, a model and a database.

`interviewloop serve` uses this. Tests use it with a scripted model, so the real interviewer, the
leak guard and the stated-number check run behind the routes without a real provider.
"""

import ipaddress
import logging
from pathlib import Path

from interviewloop.api.parts import AppParts
from interviewloop.content_format import ContentError, Problem, load_candidate_files, load_pair
from interviewloop.content_format.models import InterviewType
from interviewloop.events import EventStore
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.models.base import Provider
from interviewloop.session import Clock, DeadlinePolicy, HintTiming, SessionService
from interviewloop.settings import InterviewSettings

logger = logging.getLogger(__name__)


class ServerSetupError(ValueError):
    """The server cannot start, and the message says why."""


def check_host(host: str) -> str:
    """Only this machine may reach the server: it has no sign-in (Phase 2 runs locally)."""
    if host == "localhost":
        return "127.0.0.1"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        raise ServerSetupError(f"{host!r} is not an address on this machine") from None
    if not address.is_loopback:
        raise ServerSetupError(
            f"refusing to listen on {host}: the server has no sign-in, so it only listens on "
            "127.0.0.1"
        )
    return host


def build_parts(
    provider: Provider,
    *,
    problems_dir: Path,
    store: EventStore,
    clock: Clock,
    settings: InterviewSettings,
) -> AppParts:
    """Load every problem and fail loudly if one is broken."""
    problems: dict[str, Problem] = {}
    guards: dict[str, LeakGuard] = {}
    files = {}
    folders = (
        sorted(p for p in problems_dir.iterdir() if (p / "problem.toml").is_file())
        if (problems_dir.is_dir())
        else []
    )
    if not folders:
        raise ServerSetupError(f"no problems found in {problems_dir}")
    for folder in folders:
        try:
            problem, _ = load_pair(folder)
            files[problem.id] = load_candidate_files(folder, problem.interview_type)
            guards[problem.id] = LeakGuard.from_folder(folder)
        except (ContentError, OSError) as exc:
            raise ServerSetupError(f"{folder.name}: {exc}") from exc
        problems[problem.id] = problem
    timings: dict[InterviewType, HintTiming] = {
        "coding": settings.hint_timing("coding"),
        "design": settings.hint_timing("design"),
    }
    policy = DeadlinePolicy(settings.deadline_mode, settings.grace_seconds * 1000)
    return AppParts(
        service=SessionService(store, clock, problems, policy),
        problems=problems,
        interviewer=ModelInterviewer(provider, guards, timings),
        reply_mode=settings.reply_mode,
        files=files,
        numbers=StatedNumberExtractor(provider),
    )
