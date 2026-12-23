"""Build the pieces of the running server from the content folder, a model and a database.

`interviewloop serve` uses this. Tests use it with a scripted model, so the real interviewer, the
leak guard and the stated-number check run behind the routes without a real provider.
"""

import ipaddress
import logging
from pathlib import Path

from interviewloop.api.parts import AppParts
from interviewloop.content_format import (
    ContentError,
    JobLevel,
    Problem,
    Rubric,
    load_candidate_files,
    load_problem_rubrics,
    load_roles,
    roles_by_problem,
    roles_dir_for,
)
from interviewloop.content_format.models import InterviewType
from interviewloop.evaluator.job import ProviderSource, Scoring
from interviewloop.evaluator.store import EvaluationStore
from interviewloop.events import EventStore
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.listener import Listener
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.models.base import Provider
from interviewloop.session import Clock, HintTiming, SessionService
from interviewloop.settings import InterviewSettings
from interviewloop.speech.base import SpeechToText, Voice
from interviewloop.voice.conductor import VoiceParts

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
    db_path: Path,
    scoring_source: ProviderSource,
    scoring_model: str,
    voice_provider: Provider | None = None,
    speech: tuple[SpeechToText, Voice] | None = None,
    voice_origins: tuple[str, ...] = (),
) -> AppParts:
    """Load every problem and role, and fail loudly if one is broken.

    Spoken interviews are on when both a voice provider and speech are given.
    """
    problems: dict[str, Problem] = {}
    guards: dict[str, LeakGuard] = {}
    files = {}
    rubrics: dict[str, dict[JobLevel, Rubric]] = {}
    folders = (
        sorted(p for p in problems_dir.iterdir() if (p / "problem.toml").is_file())
        if (problems_dir.is_dir())
        else []
    )
    if not folders:
        raise ServerSetupError(f"no problems found in {problems_dir}")
    for folder in folders:
        try:
            problem, by_level = load_problem_rubrics(folder)
            files[problem.id] = load_candidate_files(folder, problem.interview_type)
            guards[problem.id] = LeakGuard.from_folder(folder)
        except (ContentError, OSError) as exc:
            raise ServerSetupError(f"{folder.name}: {exc}") from exc
        problems[problem.id] = problem
        rubrics[problem.id] = by_level
    try:
        roles = load_roles(roles_dir_for(problems_dir), problems)
    except (ContentError, OSError) as exc:
        raise ServerSetupError(str(exc)) from exc
    by_problem = roles_by_problem(roles)
    for pid, role in by_problem.items():
        missing = [lvl for lvl in role.levels if lvl not in rubrics[pid]]
        if missing:
            raise ServerSetupError(
                f"{pid}: role '{role.id}' offers {', '.join(missing)}, which has no rubric"
            )
    timings: dict[InterviewType, HintTiming] = settings.hint_timings()
    voice = None
    if voice_provider is not None and speech is not None:
        voice = VoiceParts(
            speech=speech[0],
            voice=speech[1],
            listener=Listener(voice_provider, guards),
            interviewer=ModelInterviewer(voice_provider, guards, timings, by_problem),
            origins=voice_origins,
        )
    return AppParts(
        service=SessionService(store, clock, problems),
        problems=problems,
        interviewer=ModelInterviewer(provider, guards, timings, by_problem),
        reply_mode=settings.reply_mode,
        files=files,
        numbers=StatedNumberExtractor(provider),
        scoring=Scoring(EvaluationStore(db_path), rubrics, scoring_source, scoring_model, clock),
        voice=voice,
        roles=roles,
    )
