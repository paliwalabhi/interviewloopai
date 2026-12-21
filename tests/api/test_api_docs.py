"""docs/api.md and the code must agree: routes, fields, frames and error codes."""

import inspect
import re
from pathlib import Path
from typing import get_args

from api_helpers import Rig
from pydantic import BaseModel

from interviewloop.api import models
from interviewloop.api.errors import ERROR_CODES
from interviewloop.session import BrowserTestRun

DOC = (Path(__file__).parents[2] / "docs" / "api.md").read_text()


def section(heading: str) -> str:
    start = DOC.index(heading)
    nxt = re.search(r"^#{1,4} ", DOC[start + len(heading) :], re.MULTILINE)
    return DOC[start : start + len(heading) + nxt.start()] if nxt else DOC[start:]


def test_every_route_is_documented_and_every_documented_route_exists(tmp_path: Path) -> None:
    documented = set(re.findall(r"^\| `(GET|POST)` \| `(/api[^`]*)`", DOC, re.MULTILINE))
    paths = Rig(tmp_path).app.openapi()["paths"]
    real = {
        (method.upper(), path)
        for path, methods in paths.items()
        for method in methods
        if path != "/api/openapi.json"
    }
    assert documented == real


def models_in_code() -> list[type[BaseModel]]:
    found = [
        cls
        for _, cls in inspect.getmembers(models, inspect.isclass)
        if issubclass(cls, BaseModel)
        and cls.__module__ == models.__name__
        and cls is not models._Model
    ]
    return [*found, BrowserTestRun]


def test_every_field_of_every_model_is_documented() -> None:
    for cls in models_in_code():
        block = section(f"#### `{cls.__name__}`")
        for field in cls.model_fields:
            assert f"| `{field}` |" in block, f"{cls.__name__}.{field} is not in docs/api.md"


def test_every_documented_model_exists() -> None:
    names = {cls.__name__ for cls in models_in_code()}
    documented = set(re.findall(r"^#### `(\w+)`", DOC, re.MULTILINE))
    assert documented - {"Event"} == names


def test_every_stream_frame_is_documented() -> None:
    table = section("| Frame | When |")
    documented = set(re.findall(r"^\| `(\w+)` \|", table, re.MULTILINE))
    in_code = {
        get_args(cls.model_fields["type"].annotation)[0]
        for cls in models_in_code()
        if "type" in cls.model_fields
    }
    assert documented == set(models.FRAME_TYPES)
    assert in_code == set(models.FRAME_TYPES) | set(models.VOICE_FRAME_TYPES)


def test_every_voice_frame_is_documented() -> None:
    documented = set(re.findall(r'`\{"type": "(\w+)"', section("## Voice")))
    assert documented == set(models.VOICE_FRAME_TYPES)


def test_every_error_code_is_documented() -> None:
    table = section("| Code | Status | When |")
    documented = set(re.findall(r"^\| `(\w+)` \|", table, re.MULTILINE))
    assert documented == set(ERROR_CODES)
