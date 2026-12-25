"""``interviewloop doctor``: which key is missing or refused, and whether the web app is built."""

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from interviewloop.cli import main

GEMINI = "gm-test-key-123"
ANTHROPIC = "an-test-key-456"
NAMES = (
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "GROQ_API_KEY",
    "OPENAI_COMPATIBLE_BASE_URL",
    "OPENAI_COMPATIBLE_API_KEY",
    "INTERVIEWLOOP_INTERVIEWER_MODEL",
    "INTERVIEWLOOP_EVALUATOR_MODEL",
    "INTERVIEWLOOP_FALLBACK_MODEL",
    "INTERVIEWLOOP_SPEECH_MODEL",
    "INTERVIEWLOOP_VOICE_MODEL",
    "INTERVIEWLOOP_VOICE_INTERVIEW_MODEL",
)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder with no .env and none of the settings in the environment."""
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def built(home: Path) -> Path:
    web = home / "web" / "dist"
    web.mkdir(parents=True)
    (web / "index.html").write_text("<!doctype html>", encoding="utf-8")
    return web


def both_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", GEMINI)
    monkeypatch.setenv("ANTHROPIC_API_KEY", ANTHROPIC)


Client = Callable[[], httpx.AsyncClient]


def services(
    refuse: frozenset[str] = frozenset(), seen: list[httpx.Request] | None = None
) -> Client:
    """A fake of each provider's list of models. A refused key gets the provider's own error."""

    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        host = request.url.host
        if host == "generativelanguage.googleapis.com":
            if "gemini" in refuse:
                reason = {"reason": "API_KEY_INVALID"}
                body = {"error": {"code": 400, "status": "INVALID_ARGUMENT", "details": [reason]}}
                return httpx.Response(400, json=body)
            return httpx.Response(200, json={"models": []})
        if host == "api.anthropic.com":
            if "anthropic" in refuse:
                return httpx.Response(401, json={"type": "error"})
            return httpx.Response(200, json={"data": []})
        return httpx.Response(404)

    return lambda: httpx.AsyncClient(transport=httpx.MockTransport(handle))


def run(
    capsys: pytest.CaptureFixture[str], web: Path, http: Client | None = None, *extra: str
) -> tuple[int, str]:
    code = main(["doctor", "--web-dir", str(web), *extra], http=http or services())
    out = capsys.readouterr()
    return code, out.out + out.err


def test_with_every_key_accepted_and_the_web_app_built_it_says_ready(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    both_keys(monkeypatch)
    code, text = run(capsys, built(home))
    assert code == 0, text
    assert "GEMINI_API_KEY: accepted" in text
    assert "ANTHROPIC_API_KEY: accepted" in text
    assert "Web app: built" in text
    assert "Ready" in text
    assert GEMINI not in text and ANTHROPIC not in text


def test_a_missing_key_is_named_with_what_needs_it(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", GEMINI)
    seen: list[httpx.Request] = []
    code, text = run(capsys, built(home), services(seen=seen))
    assert code == 1
    line = next(x for x in text.splitlines() if "ANTHROPIC_API_KEY" in x)
    assert "missing" in line
    assert "fallback" in line and "spoken" in line
    assert "INTERVIEWLOOP_FALLBACK_MODEL=none" in text
    assert "INTERVIEWLOOP_EVALUATOR_MODEL=gemini:gemini-3.1-flash-lite" in text
    assert "docs/install.md" in text
    assert all(r.url.host != "api.anthropic.com" for r in seen)
    assert GEMINI not in text


def test_a_refused_key_is_named_and_never_printed(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    both_keys(monkeypatch)
    code, text = run(capsys, built(home), services(refuse=frozenset({"anthropic", "gemini"})))
    assert code == 1
    assert "ANTHROPIC_API_KEY: refused" in text
    assert "GEMINI_API_KEY: refused" in text
    assert GEMINI not in text and ANTHROPIC not in text


def test_keys_go_in_headers_not_in_the_address(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    both_keys(monkeypatch)
    seen: list[httpx.Request] = []
    run(capsys, built(home), services(seen=seen))
    assert {r.url.host for r in seen} == {"generativelanguage.googleapis.com", "api.anthropic.com"}
    for request in seen:
        assert GEMINI not in str(request.url) and ANTHROPIC not in str(request.url)
        assert request.method == "GET"


def test_no_web_build_says_how_to_build_it(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    both_keys(monkeypatch)
    code, text = run(capsys, home / "web" / "dist")
    assert code == 1
    assert "Web app: not built" in text
    assert "npm --prefix web run build" in text


def test_offline_checks_only_that_keys_are_set(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    both_keys(monkeypatch)
    seen: list[httpx.Request] = []
    code, text = run(capsys, built(home), services(seen=seen), "--offline")
    assert code == 0, text
    assert seen == []
    assert "GEMINI_API_KEY: set, not checked" in text


def test_a_provider_that_cannot_be_reached_is_not_called_refused(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    both_keys(monkeypatch)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    code, text = run(
        capsys, built(home), lambda: httpx.AsyncClient(transport=httpx.MockTransport(down))
    )
    assert code == 0, text
    assert "could not check" in text
    assert "refused" not in text


def test_an_openai_compatible_model_needs_its_address_too(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    both_keys(monkeypatch)
    monkeypatch.setenv("INTERVIEWLOOP_INTERVIEWER_MODEL", "openai-compatible:some-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "oc-test-key-789")
    code, text = run(capsys, built(home), None, "--offline")
    assert code == 1
    assert "OPENAI_COMPATIBLE_BASE_URL: missing" in text
    assert "oc-test-key-789" not in text


def test_a_groq_model_is_checked_at_groq_with_the_groq_key(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    both_keys(monkeypatch)
    monkeypatch.setenv("INTERVIEWLOOP_INTERVIEWER_MODEL", "groq:openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_API_KEY", "gq-test-key-321")
    monkeypatch.setenv("OPENAI_COMPATIBLE_BASE_URL", "https://other.example/v1")
    seen: list[httpx.Request] = []
    _, text = run(capsys, built(home), services(seen=seen))
    assert "GROQ_API_KEY" in text
    assert "api.groq.com" in {r.url.host for r in seen}
    assert "other.example" not in {r.url.host for r in seen}
    assert "gq-test-key-321" not in text


def test_ci_runs_doctor_after_installing() -> None:
    workflow = (Path(__file__).parents[1] / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "interviewloop doctor" in workflow
