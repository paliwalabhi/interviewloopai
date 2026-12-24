"""The real interviewer behind the routes, the nudge route, the web mount and `serve`."""

import logging
import shutil
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1] / "interviewer"))
from api_helpers import ROOT, START_MS, frames  # noqa: E402
from interviewer_fakes import ScriptedProvider  # noqa: E402

from interviewloop.cli import Connection, main  # noqa: E402
from interviewloop.events import EventStore, StatedNumber  # noqa: E402
from interviewloop.interviewer.types import FALLBACK_LINE  # noqa: E402
from interviewloop.main import create_app  # noqa: E402
from interviewloop.models.base import MissingKeyError  # noqa: E402
from interviewloop.server import ServerSetupError, build_parts, check_host  # noqa: E402
from interviewloop.session import FakeClock  # noqa: E402
from interviewloop.settings import InterviewSettings  # noqa: E402
from interviewloop.speech.base import SpeechToText, Voice  # noqa: E402
from interviewloop.speech.fake import ScriptedVoice, TextInSpeechToText  # noqa: E402

CLEAN = "Which rule would you check first, and why?"
PROBLEMS_DIR = ROOT / "content" / "problems"


def source_of(provider: ScriptedProvider):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def source(spec: str) -> AsyncIterator[ScriptedProvider]:
        yield provider

    return source


class Served:
    def __init__(
        self,
        tmp_path: Path,
        replies: list[str | list[str]] | None = None,
        json_answers: list[Any] | None = None,
        web_dir: Path | None = None,
    ) -> None:
        self.model = ScriptedProvider(replies or [], json_answers or [])
        self.clock = FakeClock(START_MS)
        self.store = EventStore(tmp_path / "events.db")
        self.parts = build_parts(
            self.model,
            problems_dir=PROBLEMS_DIR,
            store=self.store,
            clock=self.clock,
            settings=InterviewSettings(_env_file=None),
            db_path=tmp_path / "events.db",
            scoring_source=source_of(self.model),
            scoring_model="fake:m",
        )
        self.client = TestClient(
            create_app(self.parts, web_dir),
            raise_server_exceptions=False,
            base_url="http://127.0.0.1",
        )

    def start(self, problem_id: str) -> str:
        response = self.client.post("/api/sessions", json={"problem_id": problem_id})
        assert response.status_code == 201, response.text
        return str(response.json()["session_id"])

    def turn(self, sid: str, text: str) -> list[dict[str, Any]]:
        response = self.client.post(f"/api/sessions/{sid}/turn", json={"text": text})
        assert response.status_code == 200, response.text
        return frames(response.text)


def test_a_turn_streams_the_real_interviewers_reply(tmp_path: Path) -> None:
    served = Served(tmp_path, replies=[CLEAN])
    sid = served.start("token-budget")
    out = served.turn(sid, "Can the budget be zero?")
    assert [f["type"] for f in out][0] == "accepted" and out[-1]["type"] == "done"
    said = [f for f in out if f["type"] == "interviewer"]
    assert said and said[0]["event"]["event"]["text"] == CLEAN
    assert len(served.model.stream_requests) == 1


def test_a_reply_that_leaks_the_solution_reaches_the_client_as_the_fixed_line(
    tmp_path: Path,
) -> None:
    served = Served(tmp_path)
    hint = served.parts.problems["token-budget"].hints[0].text
    served.model.replies = [hint, hint]  # the retry leaks too
    sid = served.start("token-budget")
    out = served.turn(sid, "Can the budget be zero?")
    withheld = [f for f in out if f["type"] == "withheld"]
    assert [f["event"]["event"]["text"] for f in withheld] == [FALLBACK_LINE]
    assert not any(f["type"] == "interviewer" for f in out)
    assert hint not in str(out)


def test_numbers_a_design_candidate_states_become_events(tmp_path: Path) -> None:
    proposal = {"numbers": [{"label": "average cases per second", "value": 0.8, "unit": "1/s"}]}
    served = Served(tmp_path, replies=[CLEAN], json_answers=[proposal])
    sid = served.start("shared-case")
    served.turn(sid, "That is 0.8 cases a second on average.")
    stated = [e.event for e in served.store.read(sid) if isinstance(e.event, StatedNumber)]  # type: ignore[arg-type]
    assert [s.label for s in stated] == ["average cases per second"]


def test_a_coding_turn_makes_no_number_call(tmp_path: Path) -> None:
    served = Served(tmp_path, replies=[CLEAN])
    served.turn(served.start("token-budget"), "I will use 5 buckets.")
    assert served.model.json_requests == []


def test_a_failing_number_check_does_not_break_the_turn(tmp_path: Path) -> None:
    served = Served(tmp_path, replies=[CLEAN], json_answers=[{"wrong": 1}])
    out = served.turn(served.start("shared-case"), "That is 0.8 cases a second.")
    assert out[-1]["type"] == "done" and not any(f["type"] == "error" for f in out)


def test_a_quiet_candidate_is_offered_a_hint_once_and_never_after_the_end(tmp_path: Path) -> None:
    served = Served(tmp_path)
    sid = served.start("token-budget")
    url = f"/api/sessions/{sid}/nudge"
    early = served.client.post(url)
    assert early.status_code == 200 and early.json()["offer"] is None
    served.clock.advance_minutes(7)
    late = served.client.post(url).json()
    assert late["offer"]["event"]["kind"] == "probe" and late["state"]["hint_offer_open"] is True
    assert served.client.post(url).json()["offer"] is None
    served.client.post(f"/api/sessions/{sid}/end")
    ended = served.client.post(url)
    assert ended.status_code == 200 and ended.json()["offer"] is None
    assert ended.json()["state"]["ended"] is True


def test_nudge_refuses_an_unknown_session_with_the_json_error(tmp_path: Path) -> None:
    response = Served(tmp_path).client.post("/api/sessions/nope/nudge")
    assert response.status_code == 404 and response.json()["error"]["code"] == "unknown_session"


def test_the_built_web_app_is_served_after_the_api(tmp_path: Path) -> None:
    web = tmp_path / "dist"
    web.mkdir()
    (web / "index.html").write_text("<h1>InterviewLoop</h1>")
    served = Served(tmp_path, web_dir=web)
    assert "InterviewLoop" in served.client.get("/").text
    assert served.client.get("/api/health").status_code == 200
    missing = served.client.get("/api/nothing")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"


def test_without_a_web_build_only_the_api_answers(tmp_path: Path) -> None:
    served = Served(tmp_path, web_dir=tmp_path / "missing")
    assert served.client.get("/api/health").status_code == 200
    assert served.client.get("/").status_code == 404


@pytest.mark.parametrize(
    "host",
    [
        "0.0.0.0",  # noqa: S104
        "192.168.1.5",
        "example.com",
        "::",
    ],
)
def test_only_this_machine_may_connect(host: str) -> None:
    with pytest.raises(ServerSetupError):
        check_host(host)


@pytest.mark.parametrize(
    ("host", "expected"), [("127.0.0.1", "127.0.0.1"), ("localhost", "127.0.0.1"), ("::1", "::1")]
)
def test_loopback_hosts_are_accepted(host: str, expected: str) -> None:
    assert check_host(host) == expected


def test_a_problem_folder_that_fails_to_load_stops_startup(tmp_path: Path) -> None:
    broken = tmp_path / "problems" / "bad"
    broken.mkdir(parents=True)
    (broken / "problem.toml").write_text("not = [valid")
    with pytest.raises(ServerSetupError, match="bad"):
        build_parts(
            ScriptedProvider(),
            problems_dir=tmp_path / "problems",
            store=EventStore(tmp_path / "e.db"),
            clock=FakeClock(0),
            settings=InterviewSettings(_env_file=None),
            db_path=tmp_path / "e.db",
            scoring_source=source_of(ScriptedProvider()),
            scoring_model="fake:m",
        )


def test_a_problem_that_no_role_names_stops_startup(tmp_path: Path) -> None:
    for name in ("token-budget", "shared-case"):
        shutil.copytree(PROBLEMS_DIR / name, tmp_path / "problems" / name)
    (tmp_path / "roles" / "only-coding").mkdir(parents=True)
    (tmp_path / "roles" / "only-coding" / "role.toml").write_text(
        'id = "only-coding"\ntitle = "Coding only"\nversion = "1"\n'
        'interviewer = "an engineer"\nposition = "a coding role"\n\n'
        '[[rounds]]\nname = "Coding"\nproblem = "token-budget"\n'
    )
    with pytest.raises(ServerSetupError, match="shared-case.*no role"):
        build_parts(
            ScriptedProvider(),
            problems_dir=tmp_path / "problems",
            store=EventStore(tmp_path / "e.db"),
            clock=FakeClock(0),
            settings=InterviewSettings(_env_file=None),
            db_path=tmp_path / "e.db",
            scoring_source=source_of(ScriptedProvider()),
            scoring_model="fake:m",
        )


def test_the_served_app_lists_the_roles_from_content(tmp_path: Path) -> None:
    served = Served(tmp_path)
    roles = served.client.get("/api/roles").json()["roles"]
    assert [r["id"] for r in roles] == [
        "ai-engineering",
        "data-analyst",
        "data-scientist",
        "product-manager",
        "software-engineer",
    ]


def connect_with(provider: ScriptedProvider):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(provider, lambda: 0.0, 30.0)

    return connect


def test_the_serve_command_builds_the_app_and_refuses_a_public_bind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The settings check that the configured models have keys. These are placeholders.
    for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "placeholder")
    started: list[tuple[FastAPI, str, int]] = []

    async def run_server(app: FastAPI, host: str, port: int) -> None:
        started.append((app, host, port))

    base = [
        "serve",
        "--model",
        "fake:m",
        "--db",
        str(tmp_path / "s.db"),
        "--web-dir",
        str(tmp_path),
    ]
    code = main(
        [*base, "--port", "8123"],
        connect=connect_with(ScriptedProvider()),
        run_server=run_server,
        clock=FakeClock(START_MS),
        speech=no_speech,
    )
    assert code == 0 and started[0][1:] == ("127.0.0.1", 8123)
    assert "http://127.0.0.1:8123" in capsys.readouterr().out
    refused = main(
        [*base, "--host", "0.0.0.0"],  # noqa: S104
        connect=connect_with(ScriptedProvider()),
        run_server=run_server,
        speech=no_speech,
    )
    assert refused == 1 and len(started) == 1 and "refusing" in capsys.readouterr().err


def no_speech() -> tuple[SpeechToText, Voice]:
    raise MissingKeyError("no API key is set for gemini, which speech needs")


def scripted_speech() -> tuple[SpeechToText, Voice]:
    return TextInSpeechToText(), ScriptedVoice()


@pytest.mark.parametrize("speech", [scripted_speech, no_speech], ids=["speech", "no-speech"])
def test_serve_turns_on_spoken_interviews_only_when_speech_can_be_built(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    speech: Any,
) -> None:
    for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "placeholder")
    monkeypatch.setenv(
        "INTERVIEWLOOP_VOICE_ORIGINS", "http://localhost:5173, http://127.0.0.1:5173"
    )
    started: list[FastAPI] = []

    async def run_server(app: FastAPI, host: str, port: int) -> None:
        started.append(app)

    code = main(
        ["serve", "--model", "fake:m", "--db", str(tmp_path / "s.db"), "--web-dir", str(tmp_path)],
        connect=connect_with(ScriptedProvider()),
        run_server=run_server,
        clock=FakeClock(START_MS),
        speech=speech,
    )
    voice = started[0].state.parts.voice
    out = capsys.readouterr().out
    assert code == 0
    if speech is scripted_speech:
        assert voice is not None
        assert voice.origins == ("http://localhost:5173", "http://127.0.0.1:5173")
        assert "Spoken interviews on" in out
    else:
        assert voice is None
        assert "Spoken interviews are off" in out and "gemini" in out


def test_serve_writes_the_apps_log_to_a_file_beside_the_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "placeholder")

    async def run_server(app: FastAPI, host: str, port: int) -> None:
        logging.getLogger("interviewloop.voice").info("voice line ended session_id=%s", "s-1")

    args = ["serve", "--model", "fake:m", "--db", str(tmp_path / "s.db")]
    args += ["--web-dir", str(tmp_path)]
    assert (
        main(
            args, connect=connect_with(ScriptedProvider()), run_server=run_server, speech=no_speech
        )
        == 0
    )
    written = (tmp_path / "interviewloop.log").read_text(encoding="utf-8")
    assert "INFO interviewloop.voice voice line ended session_id=s-1" in written
    assert logging.getLogger("interviewloop").handlers == []
