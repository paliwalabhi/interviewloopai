"""Read a session from a JSON file: ``{"meta": ..., "events": [...]}``."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from interviewloop.events import Event, NewEvent, SessionMeta


class SessionFileError(ValueError):
    """The file is missing, is not JSON, or has a wrong field."""


class SessionFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meta: SessionMeta
    events: list[NewEvent]


def load_session_file(path: Path) -> tuple[SessionMeta, list[Event]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SessionFileError(f"{path.name}: file not found at {path}") from exc
    except json.JSONDecodeError as exc:
        raise SessionFileError(f"{path.name}: not valid JSON: {exc}") from exc
    try:
        parsed = SessionFile.model_validate(raw)
    except ValidationError as exc:
        lines = []
        for err in exc.errors(include_url=False, include_input=False):
            where = ".".join(str(part) for part in err["loc"])
            lines.append(f"{path.name}: {where}: {err['msg']}")
        raise SessionFileError("\n".join(lines)) from exc
    events = [Event(seq=i, event=e) for i, e in enumerate(parsed.events, start=1)]
    return parsed.meta, events
