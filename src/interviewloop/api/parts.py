"""The pieces the API is built from. Tests and the server pass their own."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from interviewloop.content_format import Problem, ProblemFiles
from interviewloop.interviewer.types import Interviewer
from interviewloop.session import SessionService
from interviewloop.settings import ReplyMode


@dataclass(frozen=True)
class AppParts:
    service: SessionService
    problems: Mapping[str, Problem]
    interviewer: Interviewer
    reply_mode: ReplyMode = "checked"
    # The starter code and visible tests, by problem id. A problem with no entry sends empty text.
    files: Mapping[str, ProblemFiles] = field(default_factory=dict)
