"""The pieces the API is built from. Tests and the server pass their own."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from interviewloop.content_format import CandidateFiles, Problem, Role
from interviewloop.evaluator.job import Scoring
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.types import Interviewer
from interviewloop.session import SessionService
from interviewloop.settings import ReplyMode
from interviewloop.voice.conductor import VoiceParts


@dataclass(frozen=True)
class AppParts:
    service: SessionService
    problems: Mapping[str, Problem]
    interviewer: Interviewer
    reply_mode: ReplyMode = "checked"
    # Starter code and visible tests by problem id. No entry means the problem has neither.
    files: Mapping[str, CandidateFiles] = field(default_factory=dict)
    # Finds the numbers a design candidate states. None turns it off, as in tests with no model.
    numbers: StatedNumberExtractor | None = None
    # Scores an ended session when asked. None means the routes answer 503 scoring_unavailable.
    scoring: Scoring | None = None
    # Spoken interviews. None means the voice socket refuses every connection.
    voice: VoiceParts | None = None
    # The roles by id, in the order the picker shows them. Empty in tests that need none.
    roles: Mapping[str, Role] = field(default_factory=dict)
