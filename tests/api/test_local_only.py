"""Only pages served by this server may use the API (security review 2026-12-24, H1).

A page on another site can make the browser send requests to 127.0.0.1 with DNS rebinding: its
own name starts to resolve to this machine, so the browser sends the page's requests here with
`Host: evil.example:8770` and treats the answers as same-origin. Each test below plays one of the
three attacks the review confirmed, then shows the same request from the app itself still works.
"""

from pathlib import Path

import httpx
import pytest
from test_scoring_routes import GOOD, Rig, close_clients, model  # noqa: F401

from interviewloop.events import SessionId

# What a rebound page's requests look like: its own name, now pointing at this machine.
EVIL = "http://evil.example:8770"


def code_of(response: httpx.Response) -> str:
    return str(response.json()["error"]["code"])


def test_a_rebound_page_cannot_read_the_saved_interviews(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model()})
    said = rig.client.get("/api/export?transcripts=true").json()["sessions"][0]["transcript"]
    assert said, "the session holds a transcript to steal"

    stolen = rig.client.get(f"{EVIL}/api/export?transcripts=true")
    assert stolen.status_code == 400
    assert code_of(stolen) == "bad_host"
    assert said[0]["text"] not in stolen.text
    listed = rig.client.get(f"{EVIL}/api/sessions")
    assert listed.status_code == 400
    assert rig.sid not in listed.text


def test_a_rebound_page_cannot_start_paid_model_calls(tmp_path: Path) -> None:
    fake = model(GOOD, GOOD, GOOD)
    rig = Rig(tmp_path, {"fake:a": fake})
    rig.end()

    rescore = rig.client.post(f"{EVIL}/api/sessions/{rig.sid}/rescore", json={})
    assert rescore.status_code == 400
    assert code_of(rescore) == "bad_host"
    created = rig.client.post(f"{EVIL}/api/sessions", json={"problem_id": "x"})
    assert created.status_code == 400
    turn = rig.client.post(f"{EVIL}/api/sessions/{rig.sid}/turn", json={"text": "hello"})
    assert turn.status_code == 400
    assert rig.status()["status"] == "not_started"
    assert fake.requests == []
    assert len(rig.client.get("/api/sessions").json()["sessions"]) == 1

    # The app's own "Evaluate now" still reaches the model.
    rig.evaluate()
    assert rig.wait()["status"] == "evaluated"
    assert len(fake.requests) > 0


def test_another_site_cannot_write_even_on_a_local_host_name(tmp_path: Path) -> None:
    rig = Rig(tmp_path, {"fake:a": model()})
    for origin in ("https://evil.example", "http://localhost:3000", "null"):
        ended = rig.client.post(f"/api/sessions/{rig.sid}/end", headers={"origin": origin})
        assert ended.status_code == 403, origin
        assert code_of(ended) == "bad_origin"
    assert not rig.client.get(f"/api/sessions/{rig.sid}/state").json()["ended"]


@pytest.mark.parametrize(
    "host",
    [
        "evil.example",
        "evil.example:8000",
        "localhost.evil.example",
        "127.0.0.1.nip.io:8000",
        "app.localhost:8000",
        "0.0.0.0:8000",
        "10.0.0.5:8000",
        "",
    ],
)
def test_any_other_host_name_is_refused(tmp_path: Path, host: str) -> None:
    rig = Rig(tmp_path, {"fake:a": model()})
    response = rig.client.get("/api/health", headers={"host": host})
    assert response.status_code == 400
    assert code_of(response) == "bad_host"
    assert "Traceback" not in response.text


@pytest.mark.parametrize(
    ("base", "origin"),
    [
        # `interviewloop serve`, opened as the install guide says.
        ("http://127.0.0.1:8000", "http://127.0.0.1:8000"),
        ("http://localhost:8000", "http://localhost:8000"),
        ("http://[::1]:8000", "http://[::1]:8000"),
        # The Vite dev server and `vite preview` pass their own Host header through their proxy.
        ("http://localhost:5173", "http://localhost:5173"),
        ("http://127.0.0.1:4173", "http://127.0.0.1:4173"),
        # A same-origin GET carries no Origin header.
        ("http://127.0.0.1:8000", None),
    ],
)
def test_the_app_itself_still_works(tmp_path: Path, base: str, origin: str | None) -> None:
    rig = Rig(tmp_path, {"fake:a": model()})
    headers = {} if origin is None else {"origin": origin}
    assert rig.client.get(f"{base}/api/health", headers=headers).status_code == 200
    ended = rig.client.post(f"{base}/api/sessions/{rig.sid}/end", headers=headers)
    assert ended.status_code == 200, ended.text
    assert rig.service.state(SessionId(rig.sid)).ended
