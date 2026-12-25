"""``interviewloop doctor``: which key is missing or refused, and whether the web app is built.

It never prints a key. A key is checked by asking its provider for the list of models, which
costs nothing, with the key in a header as the adapters send it.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import httpx
from pydantic import SecretStr, model_validator

from interviewloop.models.base import parse_spec
from interviewloop.settings import Settings, SpeechSettings

KeyState = Literal["missing", "accepted", "refused", "unchecked", "unknown"]

KEY_NAMES = {
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "openai-compatible": "OPENAI_COMPATIBLE_API_KEY",
}
BASE_URL_NAME = "OPENAI_COMPATIBLE_BASE_URL"
GROQ_BASE = "https://api.groq.com/openai/v1"
BUILD_COMMAND = "npm --prefix web ci && npm --prefix web run build"
SERVE_COMMAND = "uv run interviewloop serve"
TIMEOUT_S = 10.0


class DoctorSettings(Settings):
    """The settings as written, without the check that every chosen model has its key."""

    # The same name replaces the parent's check, which would stop at the first missing key.
    @model_validator(mode="after")
    def _keys_for_chosen_models(self) -> "DoctorSettings":
        return self


@dataclass
class KeyReport:
    name: str
    state: KeyState
    uses: list[str]
    # A fix the user can make instead of setting the key, such as turning the fallback off.
    instead: str | None = None


@dataclass
class Diagnosis:
    keys: list[KeyReport] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    web_built: bool = False

    @property
    def ready(self) -> bool:
        bad = any(k.state in ("missing", "refused") for k in self.keys)
        return self.web_built and not bad and not self.problems


@dataclass
class _Need:
    provider: str
    uses: list[str] = field(default_factory=list)


def _needs(settings: DoctorSettings, speech: SpeechSettings) -> tuple[list[_Need], list[str]]:
    """Each provider in use, with what uses it, and any model setting that cannot be read."""
    wanted: list[tuple[str, str]] = [
        (settings.interviewer_model, "the interviewer"),
        (settings.evaluator_model, "the evaluator"),
    ]
    if settings.fallback_spec is not None:
        wanted.append((settings.fallback_spec, "the fallback model"))
    wanted += [
        (speech.speech_model, "spoken interviews"),
        (speech.voice_model, "spoken interviews"),
        (speech.voice_interview_model, "spoken interviews"),
    ]
    needs: dict[str, _Need] = {}
    problems: list[str] = []
    for spec, use in wanted:
        try:
            provider, _ = parse_spec(spec)
        except ValueError as exc:
            problems.append(f"{use}: {exc}")
            continue
        if provider not in KEY_NAMES:
            problems.append(f"{use}: unknown provider {provider!r} in {spec!r}")
            continue
        need = needs.setdefault(KEY_NAMES[provider], _Need(provider))
        if use not in need.uses:
            need.uses.append(use)
    return list(needs.values()), problems


def _key(settings: DoctorSettings, provider: str) -> SecretStr | None:
    if provider == "gemini":
        return settings.gemini_api_key
    if provider == "anthropic":
        return settings.anthropic_api_key
    if provider == "openai":
        return settings.openai_api_key
    if provider == "groq":
        return settings.groq_api_key or settings.openai_compatible_api_key
    return settings.openai_compatible_api_key


def _request(provider: str, key: str, base_url: str | None) -> httpx.Request:
    if provider == "gemini":
        return httpx.Request(
            "GET",
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"pageSize": "1"},
            headers={"x-goog-api-key": key},
        )
    if provider == "anthropic":
        return httpx.Request(
            "GET",
            "https://api.anthropic.com/v1/models",
            params={"limit": "1"},
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
        )
    if provider == "openai":
        base = "https://api.openai.com/v1"
    else:
        base = (base_url or GROQ_BASE).rstrip("/")
    return httpx.Request("GET", f"{base}/models", headers={"Authorization": f"Bearer {key}"})


def _refused(provider: str, response: httpx.Response) -> bool:
    if response.status_code in (401, 403):
        return True
    # Gemini answers a bad key with 400 and the reason API_KEY_INVALID.
    return (
        provider == "gemini" and response.status_code == 400 and "API_KEY_INVALID" in response.text
    )


async def _check(client: httpx.AsyncClient, request: httpx.Request, provider: str) -> KeyState:
    try:
        response = await client.send(request)
    except httpx.HTTPError:
        return "unknown"
    if _refused(provider, response):
        return "refused"
    if response.is_success:
        return "accepted"
    return "unknown"


def _without(uses: list[str]) -> str | None:
    """The settings that would do without a provider's key, or None when something needs it."""
    spoken = [u for u in uses if u.startswith("spoken")]
    if len(spoken) == len(uses) or set(uses) - {"the evaluator", "the fallback model", *spoken}:
        return None
    lines = []
    if "the evaluator" in uses:
        lines.append("INTERVIEWLOOP_EVALUATOR_MODEL=gemini:gemini-3.1-flash-lite")
    if "the fallback model" in uses:
        lines.append("INTERVIEWLOOP_FALLBACK_MODEL=none")
    text = " and ".join(lines)
    return f"{text}, which leaves spoken interviews off" if spoken else text


async def diagnose(
    settings: DoctorSettings,
    speech: SpeechSettings,
    web_dir: Path,
    client: httpx.AsyncClient | None,
) -> Diagnosis:
    """``client`` is None when offline: keys are then only checked to be set."""
    needs, problems = _needs(settings, speech)
    result = Diagnosis(problems=problems, web_built=(web_dir / "index.html").is_file())
    for need in needs:
        name = KEY_NAMES[need.provider]
        if need.provider == "openai-compatible" and not settings.openai_compatible_base_url:
            result.problems.append(
                f"{BASE_URL_NAME}: missing. Needed by {_join(need.uses)}, "
                "which use an OpenAI-compatible model"
            )
        instead = _without(need.uses)
        key = _key(settings, need.provider)
        if key is None:
            result.keys.append(KeyReport(name, "missing", need.uses, instead))
            continue
        if client is None:
            result.keys.append(KeyReport(name, "unchecked", need.uses))
            continue
        request = _request(
            need.provider, key.get_secret_value(), settings.base_url_for(need.provider)
        )
        result.keys.append(KeyReport(name, await _check(client, request, need.provider), need.uses))
    return result


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


_STATE_TEXT: dict[KeyState, str] = {
    "accepted": "accepted",
    "refused": "refused by the provider. Check that it was copied whole and is still active",
    "missing": "missing",
    "unchecked": "set, not checked",
    "unknown": "set, but could not check it, because the provider did not answer",
}


def render(result: Diagnosis, web_dir: Path) -> str:
    lines = ["Keys"]
    for key in result.keys:
        line = f"- {key.name}: {_STATE_TEXT[key.state]}. Used by {_join(key.uses)}."
        if key.state == "missing":
            line += " Set it in .env; docs/install.md says how to get one."
            if key.instead:
                line += f" Or set {key.instead}."
        lines.append(line)
    for problem in result.problems:
        lines.append(f"- {problem}.")
    if result.web_built:
        lines.append(f"Web app: built ({web_dir}).")
    else:
        lines.append(f"Web app: not built. Build it with: {BUILD_COMMAND}")
    if result.ready:
        lines.append(f"Ready. Start it with {SERVE_COMMAND} and open http://127.0.0.1:8000")
    else:
        lines.append("Not ready yet: fix the lines above, then run interviewloop doctor again.")
    return "\n".join(lines) + "\n"


HttpClient = Callable[[], httpx.AsyncClient]


def new_doctor_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT_S))
