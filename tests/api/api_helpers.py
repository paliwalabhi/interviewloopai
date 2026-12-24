"""Shared pieces for the API tests."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from interviewloop.api.parts import AppParts
from interviewloop.content_format import find_role, load_candidate_files, load_pair
from interviewloop.events import EventStore
from interviewloop.interviewer.scripted import ScriptedInterviewer
from interviewloop.interviewer.types import Interviewer, ReplyPart
from interviewloop.main import create_app
from interviewloop.session import FakeClock, SessionService
from interviewloop.settings import ReplyMode

ROOT = Path(__file__).parents[2]
START_MS = 1_800_000_000_000
FOLDERS = {p: ROOT / "content" / "problems" / p for p in ("token-budget", "shared-case")}
PROBLEMS = {
    p: load_pair(ROOT / "content" / "problems" / p)[0] for p in ("token-budget", "shared-case")
}
# The roles of these two problems only, by role id.
ROLES = {r.id: r for r in (find_role(ROOT / "content" / "roles", p) for p in PROBLEMS)}


class Rig:
    def __init__(
        self,
        tmp_path: Path,
        script: Sequence[str | Sequence[ReplyPart]] = (),
        mode: ReplyMode = "checked",
        interviewer: Interviewer | None = None,
    ) -> None:
        self.store = EventStore(tmp_path / "events.db")
        self.clock = FakeClock(START_MS)
        self.service = SessionService(self.store, self.clock, PROBLEMS)
        parts = AppParts(
            service=self.service,
            problems=PROBLEMS,
            interviewer=interviewer or ScriptedInterviewer(script),
            roles=ROLES,
            reply_mode=mode,
            files={
                p: load_candidate_files(
                    f,
                    PROBLEMS[p].interview_type,
                    needs_hidden_tests=PROBLEMS[p].hidden_tests_stage is not None,
                )
                for p, f in FOLDERS.items()
            },
        )
        self.app = create_app(parts)
        self.client = TestClient(
            self.app, raise_server_exceptions=False, base_url="http://127.0.0.1"
        )

    def start(self, problem_id: str = "shared-case") -> str:
        response = self.client.post("/api/sessions", json={"problem_id": problem_id})
        assert response.status_code == 201, response.text
        return str(response.json()["session_id"])


def frames(body: str) -> list[dict[str, Any]]:
    """Parse a server-sent event stream into frames, checking the event name equals the type."""
    out: list[dict[str, Any]] = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        frame = json.loads(lines["data"])
        assert lines["event"] == frame["type"]
        out.append(frame)
    return out
