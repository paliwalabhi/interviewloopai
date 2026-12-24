"""Generated planted sessions, checked blind (``docs/planted-sessions.md``). No model is called."""

import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from interviewloop.checks.context import load_context
from interviewloop.cli import Connection, main
from interviewloop.content_format import load_problem_rubrics
from interviewloop.evaluator.facts import compute_facts
from interviewloop.evaluator.prompt import SYSTEM_PROMPT, build_user_message
from interviewloop.evaluator.session_file import load_session_file
from interviewloop.models.base import Completion, ModelRequest, T, Usage

ROOT = Path(__file__).parents[2]
PROBLEMS = ROOT / "content" / "problems"
PROBLEM = PROBLEMS / "pm-sharing-drop"
WRITER = "gemini:gemini-3.1-flash-lite"
VERIFIER = "groq:openai/gpt-oss-120b"
THIRD = "anthropic:claude-haiku-5-5"
NAMES = [f"pm-sharing-drop-senior-{tier}" for tier in ("mid", "strong", "weak")]


class Model:
    def __init__(self, spec: str, reply: Callable[[str, type[BaseModel]], dict[str, Any]]) -> None:
        self.spec = spec
        self.reply = reply
        self.requests: list[ModelRequest] = []

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.requests.append(request)
        value = schema.model_validate(self.reply(request.messages[0].content, schema))
        return Completion(value=value, usage=Usage(input_tokens=1, output_tokens=1), model="fake")

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover


def _listed(prompt: str, heading: str) -> list[str]:
    block = prompt.split(f"\n{heading}")[1].split("\n\n")[0]
    return re.findall(r"^- ([a-z0-9_]+):", block, re.MULTILINE)


def write(prompt: str, schema: type[BaseModel], *, events: int = 50) -> dict[str, Any]:
    """One candidate turn per signal to show, in the planned stages, padded to ``events``."""
    stages = _listed(prompt, "STAGES")
    hints = int(re.search(r"Hints to give: (\d)", prompt).group(1))  # type: ignore[union-attr]
    turns = [
        {"speaker": "candidate", "text": f"SHOWS {sid}. That is my point."}
        for sid in _listed(prompt, "SHOW")
    ]
    turns += [{"speaker": "hint", "text": "ignored"}] * hints
    padding = events - 1 - len(stages) - len(turns)
    turns += [{"speaker": "interviewer", "text": "Go on."}] * max(0, padding)
    out: list[dict[str, Any]] = [{"stage": stage, "turns": []} for stage in stages]
    out[0]["turns"] = turns
    return {"stages": out}


def read(
    prompt: str, schema: type[BaseModel], override: dict[str, str] | None = None
) -> dict[str, Any]:
    """A labeller that sees only the transcript. ``override`` forces an answer for a signal."""
    seen = {
        m.group(2): (int(m.group(1)), m.group(0))
        for m in re.finditer(
            r'<event seq="(\d+)" by="candidate" kind="turn">SHOWS (\w+)\.[^<]*', prompt
        )
    }
    signals: dict[str, Any] = {}
    for sid in schema.model_fields["signals"].annotation.model_fields:  # type: ignore[union-attr]
        answer = (override or {}).get(sid, "present" if sid in seen else "absent")
        evidence = []
        if answer == "present":
            seq = seen[sid][0] if sid in seen else 0
            evidence = [{"seq": seq or 1, "quote": f"SHOWS {sid}."}]
        reason = "not shown" if answer == "absent" else ""
        signals[sid] = {"answer": answer, "evidence": evidence, "reason": reason}
    return {"signals": signals, "unscored_strengths": []}


class Models:
    def __init__(self) -> None:
        self.writer = Model(WRITER, write)
        self.verifier = Model(VERIFIER, read)
        self.third = Model(THIRD, read)

    def calls(self) -> tuple[int, int, int]:
        return len(self.writer.requests), len(self.verifier.requests), len(self.third.requests)


@pytest.fixture(autouse=True)
def _in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def run(tmp_path: Path, models: Models, *args: str) -> int:
    by_spec = {WRITER: models.writer, VERIFIER: models.verifier, THIRD: models.third}

    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(by_spec[spec], lambda: 0.0, 30.0)

    limits = tmp_path / "limits.toml"
    limits.write_text(
        "".join(
            f'[models."{spec}"]\nrequests_per_minute = 600000\nrequests_per_day = 500\n'
            for spec in by_spec
        )
    )
    argv = ["review", *args, "--limits", str(limits), "--runs-dir", str(tmp_path / "runs")]
    return main(argv, connect_exact=connect)


def generate(tmp_path: Path, models: Models, folder: Path = PROBLEM, *extra: str) -> int:
    return run(
        tmp_path,
        models,
        str(folder),
        "--generate",
        "--writer",
        WRITER,
        "--verifier",
        VERIFIER,
        "--third",
        THIRD,
        *(extra or ("--yes-spend",)),
    )


def report(tmp_path: Path) -> str:
    (path,) = (tmp_path / "runs" / "review").glob("*/report.md")
    return path.read_text(encoding="utf-8")


def labels(tmp_path: Path, name: str) -> dict[str, Any]:
    text = (tmp_path / "fixtures" / "generated" / "labels" / f"{name}.json").read_text("utf-8")
    found: dict[str, Any] = json.loads(text)["signals"]
    return found


def test_agreement_writes_three_sessions_the_checks_load(tmp_path: Path) -> None:
    models = Models()

    assert generate(tmp_path, models) == 0

    assert models.calls() == (3, 3, 0)
    out = tmp_path / "fixtures" / "generated"
    cases = load_context(out, PROBLEMS).cases
    assert sorted(cases) == NAMES
    for case in cases.values():
        assert 40 <= len(case.events) <= 80
        assert case.meta.job_level == "senior"
        assert case.deletable == ()
    strong, mid, weak = (cases[f"pm-sharing-drop-senior-{t}"] for t in ("strong", "mid", "weak"))
    assert {f.answer for f in strong.labels.signals.values()} == {"present"}
    assert {f.answer for f in mid.labels.signals.values()} == {"present", "absent"}
    assert weak.labels.signals["go_names_goal"].answer == "not_assessed"
    stages = compute_facts(list(weak.events), weak.problem).stages_reached
    assert stages == ("clarify", "split", "causes")
    assert compute_facts(list(weak.events), weak.problem).hint_count == 2
    text = report(tmp_path)
    assert [x for x in text.splitlines() if x and not x.lstrip().startswith(("#", "- "))] == []
    assert "Flagged signals: none" in text
    assert "Signals that needed the third model: 0 of " in text
    assert "ranking weak < mid < strong: correct" in text


def test_the_labellers_see_the_evaluator_prompt_and_nothing_of_the_plan(tmp_path: Path) -> None:
    models = Models()
    models.verifier.reply = lambda p, s: read(p, s, {"cl_definition": "absent"})

    generate(tmp_path, models)

    problem, rubrics = load_problem_rubrics(PROBLEM)
    out = tmp_path / "fixtures" / "generated" / "sessions"
    expected = []
    for tier in ("weak", "mid", "strong"):
        _, events = load_session_file(out / f"pm-sharing-drop-senior-{tier}.json")
        expected.append(
            build_user_message(rubrics["senior"], compute_facts(events, problem), events)
        )
    assert [r.messages[0].content for r in models.verifier.requests] == expected
    assert {r.system for r in models.verifier.requests + models.third.requests} == {SYSTEM_PROMPT}
    asked = [r.messages[0].content for r in models.third.requests]
    assert asked and all(prompt in expected for prompt in asked)


def test_the_same_replies_give_the_same_files(tmp_path: Path) -> None:
    out = tmp_path / "fixtures" / "generated"
    generate(tmp_path, Models())
    first = {p.relative_to(out): p.read_bytes() for p in out.rglob("*.json")}

    generate(tmp_path, Models())

    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*.json")} == first
    assert len(first) == 7


@pytest.mark.parametrize("third", ["present", "absent"])
def test_two_of_three_decide_a_disputed_signal(tmp_path: Path, third: str) -> None:
    models = Models()
    models.verifier.reply = lambda p, s: read(p, s, {"cl_definition": "absent"})
    models.third.reply = lambda p, s: read(p, s, {"cl_definition": third})

    # Weak shows cl_definition too, so all three sessions plan it present.
    assert generate(tmp_path, models) == 0

    assert models.calls() == (3, 3, 3)
    assert labels(tmp_path, "pm-sharing-drop-senior-strong")["cl_definition"]["answer"] == third
    assert "Signals that needed the third model: 3 of " in report(tmp_path)


def test_no_two_alike_flags_the_signal_and_blocks_the_set(tmp_path: Path) -> None:
    models = Models()
    models.verifier.reply = lambda p, s: read(p, s, {"cl_definition": "absent"})
    models.third.reply = lambda p, s: read(p, s, {"cl_definition": "not_assessed"})

    assert generate(tmp_path, models) == 1

    assert not (tmp_path / "fixtures" / "generated").exists()
    text = report(tmp_path)
    assert (
        "- pm-sharing-drop-senior-strong cl_definition: planned present, verifier absent, "
        "third not_assessed" in text
    )
    assert "Nothing was written" in text


def test_an_invented_quote_gets_one_more_try(tmp_path: Path) -> None:
    models = Models()
    replies: list[str] = []

    def once_invented(prompt: str, schema: type[BaseModel]) -> dict[str, Any]:
        reply = read(prompt, schema)
        if not replies:
            reply["signals"]["cl_definition"]["evidence"][0]["quote"] = "words never said"
        replies.append(prompt)
        return reply

    models.verifier.reply = once_invented

    assert generate(tmp_path, models) == 0
    assert models.calls() == (3, 4, 0)
    assert "not_found" in replies[1]


def test_a_quote_that_stays_invented_blocks_the_set(tmp_path: Path) -> None:
    models = Models()

    def invented(prompt: str, schema: type[BaseModel]) -> dict[str, Any]:
        reply = read(prompt, schema)
        reply["signals"]["cl_definition"]["evidence"][0]["quote"] = "words never said"
        return reply

    models.verifier.reply = invented

    assert generate(tmp_path, models) == 1
    assert models.calls() == (1, 2, 0)
    assert not (tmp_path / "fixtures" / "generated").exists()
    assert "not_found" in report(tmp_path)


@pytest.mark.parametrize("events", [39, 81])
def test_a_session_outside_40_to_80_events_is_refused(tmp_path: Path, events: int) -> None:
    models = Models()
    models.writer.reply = lambda p, s: write(p, s, events=events)

    assert generate(tmp_path, models) == 1

    assert models.calls() == (2, 0, 0)
    assert f"{events} events, not 40 to 80" in report(tmp_path)
    assert not (tmp_path / "fixtures" / "generated").exists()


@pytest.mark.parametrize(
    ("third", "complaint"),
    [
        ("openai:gpt-6", "both openai"),
        ("openai-compatible:google/gemma-4", "both google"),
        ("openai-compatible:acme/frontier-1", "cannot tell the model family"),
    ],
)
def test_models_of_one_family_or_of_an_unknown_one_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], third: str, complaint: str
) -> None:
    models = Models()

    code = run(
        tmp_path,
        models,
        str(PROBLEM),
        "--generate",
        "--writer",
        WRITER,
        "--verifier",
        VERIFIER,
        "--third",
        third,
        "--yes-spend",
    )

    assert code == 1
    assert complaint in capsys.readouterr().err
    assert models.calls() == (0, 0, 0)


def test_a_round_that_is_not_case_or_behavioural_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    models = Models()

    assert generate(tmp_path, models, PROBLEMS / "token-budget") == 1
    assert "case and behavioural rounds only" in capsys.readouterr().err
    assert models.calls() == (0, 0, 0)


def test_a_paid_model_needs_yes_spend(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    models = Models()

    assert generate(tmp_path, models, PROBLEM, "--level", "senior") == 1
    assert "Add --yes-spend" in capsys.readouterr().err
    assert models.calls() == (0, 0, 0)


@pytest.mark.parametrize(
    "folder",
    sorted(
        p
        for p in PROBLEMS.iterdir()
        if re.search(r'interview_type = "(case|behavioural)"', (p / "problem.toml").read_text())
    ),
    ids=lambda p: p.name,
)
@pytest.mark.parametrize("level", ["mid", "senior"])
def test_every_case_and_behavioural_rubric_plans_a_rising_set(
    tmp_path: Path, folder: Path, level: str
) -> None:
    assert generate(tmp_path, Models(), folder, "--level", level, "--yes-spend") == 0

    assert "ranking weak < mid < strong: correct" in report(tmp_path)
