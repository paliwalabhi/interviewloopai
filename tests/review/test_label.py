"""Blind labelling of sessions that already have labels. No model is called."""

import json
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest

from interviewloop.cli import Connection, main
from interviewloop.evaluator.findings import RunFindings
from interviewloop.evaluator.schema import to_wire
from interviewloop.models.base import Completion, ModelRequest, ProviderServerError, T, Usage

ROOT = Path(__file__).parents[2]
FIXTURES = ROOT / "fixtures"
VERIFIER = "groq:openai/gpt-oss-120b"
NAME = "coding-strong"


class Labeller:
    spec = VERIFIER

    def __init__(self, findings: RunFindings | Exception) -> None:
        self.findings = findings
        self.requests: list[ModelRequest] = []

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.requests.append(request)
        if isinstance(self.findings, Exception):
            raise self.findings
        wire: dict[str, Any] = to_wire(self.findings)
        wanted = schema.model_fields["signals"].annotation.model_fields  # type: ignore[union-attr]
        wire["signals"] = {sid: wire["signals"][sid] for sid in wanted}
        value = schema.model_validate(wire)
        return Completion(value=value, usage=Usage(input_tokens=1, output_tokens=1), model="fake")

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover


@pytest.fixture
def fixtures(tmp_path: Path) -> Path:
    out = tmp_path / "set"
    for folder in ("sessions", "labels"):
        (out / folder).mkdir(parents=True)
        shutil.copyfile(FIXTURES / folder / f"{NAME}.json", out / folder / f"{NAME}.json")
    (out / "deletable.json").write_text("{}")
    return out


def labelled(fixtures: Path) -> RunFindings:
    return RunFindings.model_validate_json((fixtures / "labels" / f"{NAME}.json").read_text())


def run(tmp_path: Path, model: Labeller, fixtures: Path) -> int:
    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(model, lambda: 0.0, 30.0)

    limits = tmp_path / "limits.toml"
    limits.write_text(
        f'[models."{VERIFIER}"]\nrequests_per_minute = 600000\nrequests_per_day = 500\n'
    )
    argv = ["review", "--label", str(fixtures), "--verifier", VERIFIER, "--limits", str(limits)]
    return main([*argv, "--runs-dir", str(tmp_path / "runs")], connect_exact=connect)


def test_it_reports_agreement_on_core_labels_and_changes_no_file(
    tmp_path: Path, fixtures: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = {p: p.read_bytes() for p in fixtures.rglob("*.json")}
    model = Labeller(labelled(fixtures))

    assert run(tmp_path, model, fixtures) == 0

    out = capsys.readouterr().out
    assert "Core labels matched:" in out
    assert "(100%)" in out
    assert len(model.requests) == 1
    assert {p: p.read_bytes() for p in fixtures.rglob("*.json")} == before
    (path,) = (tmp_path / "runs" / "review").glob("*/report.md")
    lines = path.read_text(encoding="utf-8").splitlines()
    assert [x for x in lines if x and not x.startswith(("#", "- "))] == []


def test_below_the_bar_names_each_difference_and_exits_nonzero(
    tmp_path: Path, fixtures: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    given = json.loads((fixtures / "labels" / f"{NAME}.json").read_text())
    for signal_id in given["signals"]:
        given["signals"][signal_id] = {"answer": "absent", "reason": "no"}

    assert run(tmp_path, Labeller(RunFindings.model_validate(given)), fixtures) == 1

    out = capsys.readouterr().out
    assert "(0%)" in out
    assert f"- {NAME} cx_states_time: label present, verifier absent" in out


def test_a_failed_call_gives_no_agreement(
    tmp_path: Path, fixtures: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, Labeller(ProviderServerError()), fixtures) == 1

    out = capsys.readouterr().out
    assert "Core labels matched: not scored" in out
    assert f"failed {NAME}: ProviderServerError" in out
