import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fake_model import PROBLEM_DIR, SESSION_FILE, FakeModel, load_fixture, with_quote

from interviewloop.cli import Connection, _parser, main
from interviewloop.models.base import (
    Completion,
    MissingKeyError,
    ModelRequest,
    Provider,
    ProviderServerError,
    T,
)

FIX = load_fixture()
ROOT = Path(__file__).parents[1]
GEMINI = "gemini:gemini-3.1-flash-lite"
HAIKU = "anthropic:claude-haiku-5-5"
GPT_OSS = "groq:openai/gpt-oss-120b"


def connect_with(model: FakeModel):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        provider: Provider = model
        yield Connection(provider, lambda: 0.0, 5.0)

    return connect


def imported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> tuple[str, Path]:
    db = tmp_path / "test.db"
    assert main(["import", str(SESSION_FILE), "--db", str(db)]) == 0
    session_id = capsys.readouterr().out.strip()
    assert re.fullmatch(r"[0-9a-f]{32}", session_id)
    return session_id, db


def evaluate_args(session_id: str, db: Path, *extra: str) -> list[str]:
    return [
        "evaluate",
        session_id,
        "--model",
        "fake:model",
        "--db",
        str(db),
        "--problem-dir",
        str(PROBLEM_DIR),
        *extra,
    ]


def test_import_rejects_a_malformed_file_and_names_the_field(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = json.loads(SESSION_FILE.read_text())
    broken["meta"]["interview_type"] = "poetry"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(broken))
    assert main(["import", str(bad), "--db", str(tmp_path / "t.db")]) == 1
    err = capsys.readouterr().err
    assert "meta.interview_type" in err and "Traceback" not in err


def test_evaluate_prints_every_dimension_quote_and_the_not_validated_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session_id, db = imported(tmp_path, capsys)
    good = FIX.findings
    out_file = tmp_path / "report.json"
    code = main(
        evaluate_args(session_id, db, "--out", str(out_file)),
        connect=connect_with(FakeModel(good, good, good)),
    )
    out = capsys.readouterr().out
    assert code == 0
    for dimension in FIX.rubric.dimensions:
        assert dimension.name in out
    assert "Scores are not yet validated against human interviewers." in out
    assert '[seq 2] "can pinned messages ever be dropped"' in out
    assert "why not higher" in out or "caps applied" in out
    assert "paste events 1" in out
    assert json.loads(out_file.read_text())["status"] == "evaluated"


def test_every_printed_quote_is_in_the_session_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session_id, db = imported(tmp_path, capsys)
    main(
        evaluate_args(session_id, db),
        connect=connect_with(FakeModel(FIX.findings, FIX.findings, FIX.findings)),
    )
    out = capsys.readouterr().out
    session_text = SESSION_FILE.read_text()
    quotes = re.findall(r'\[seq \d+\] "(.+?)"', out)
    assert quotes
    for quote in quotes:
        assert quote in session_text.replace("\\n", " ")


def test_a_failed_evaluation_exits_1_and_prints_no_score(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session_id, db = imported(tmp_path, capsys)
    bad = with_quote(FIX.findings, "a_ask", "words the candidate never said")
    code = main(
        evaluate_args(session_id, db),
        connect=connect_with(FakeModel(bad, bad)),
    )
    out = capsys.readouterr().out
    assert code == 1
    assert "FAILED. No score was produced." in out
    assert "level" not in out.lower().replace("highest level", "")


def test_an_unknown_session_exits_1_with_a_short_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(evaluate_args("nosuchid", tmp_path / "t.db"), connect=connect_with(FakeModel()))
    captured = capsys.readouterr()
    assert code == 1
    assert captured.err.strip() == "no session with id nosuchid"
    assert "Traceback" not in captured.err + captured.out


def test_a_missing_problem_folder_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session_id, db = imported(tmp_path, capsys)
    args = evaluate_args(session_id, db)
    args[args.index("--problem-dir") + 1] = str(tmp_path / "nope")
    assert main(args, connect=connect_with(FakeModel())) == 1
    assert "problem.toml" in capsys.readouterr().err


@pytest.fixture
def bare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty working folder and no settings, so no .env or key reaches the command."""
    for name in list(os.environ):
        if name.startswith("INTERVIEWLOOP_") or name.endswith(("_API_KEY", "_BASE_URL")):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "not-a-key")


@asynccontextmanager
async def no_key(spec: str) -> AsyncIterator[Connection]:
    raise MissingKeyError("no API key is set for gemini")
    yield  # pragma: no cover


def failed(capsys: pytest.CaptureFixture[str], argv: list[str], **seams: Any) -> str:
    assert main(argv, **seams) == 1
    return capsys.readouterr().err


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (
            ["review", "x", "--revise", "--writer", "w", "--critic", "c", "--third", "t"],
            "--revise takes a problem folder or --faults, --writer and --critic",
        ),
        (["review", "--label", "x"], "--label needs --verifier"),
        (
            ["review", "x", "--generate", "--writer", "w"],
            "--generate needs a problem folder, --writer, --verifier and --third",
        ),
        (
            ["review", "x", "--writer", "w"],
            "--writer needs --generate or --revise, --verifier and --third need --generate",
        ),
        (["review", "--faults", "x"], "--faults needs --critic"),
        (["review", "--label", "nope", "--verifier", GEMINI], "no session files in nope/sessions"),
        (["export", "--db", "nope.db", "--out", "out.json"], "no database at nope.db"),
        (["check", "--model", GEMINI, "--fixtures", "nope"], "no session files in nope/sessions"),
    ],
)
def test_a_refused_command_says_why(
    bare: Path, capsys: pytest.CaptureFixture[str], argv: list[str], message: str
) -> None:
    assert failed(capsys, argv) == message + "\n"


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (
            ["--model", GEMINI, "--concurrency", "0"],
            "--concurrency must be at least 1",
        ),
        (
            ["--model", "nocolon"],
            "model spec must look like provider:model, got 'nocolon'",
        ),
        (
            ["--model", HAIKU],
            f"{HAIKU} is a paid model. Worst case $",
        ),
    ],
)
def test_check_refuses_before_any_call(
    bare: Path, capsys: pytest.CaptureFixture[str], argv: list[str], message: str
) -> None:
    (bare / "content").symlink_to(ROOT / "content")
    err = failed(capsys, ["check", *argv, "--fixtures", str(ROOT / "fixtures")])
    assert err.startswith(message) and err.count("\n") == 1


def test_a_critic_with_no_key_says_so(bare: Path, capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["review", str(ROOT / "content/problems/token-budget"), "--critic", GEMINI]
    argv += ["--limits", str(ROOT / "check_limits.toml")]
    assert failed(capsys, argv, connect_exact=no_key) == "no API key is set for gemini\n"


def test_generate_refuses_a_level_with_no_rubric(
    bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = bare / "pm-saying-no"
    shutil.copytree(ROOT / "content/problems/pm-saying-no", folder)
    (folder / "rubric-mid.toml").unlink()
    argv = ["review", str(folder), "--generate", "--level", "mid"]
    argv += ["--writer", GEMINI, "--verifier", HAIKU, "--third", GPT_OSS]
    assert failed(capsys, argv) == "pm-saying-no has no mid rubric\n"


def test_serve_refuses_a_folder_with_no_problems(
    bare: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    keys(monkeypatch)

    def no_speech() -> Any:
        raise MissingKeyError("no API key is set for speech")

    err = failed(
        capsys,
        ["serve", "--problems-dir", "nope"],
        connect=connect_with(FakeModel()),
        speech=no_speech,
    )
    assert err == "no problems found in nope\n"


def test_simulate_refuses_a_bad_model_spec(
    bare: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    keys(monkeypatch)
    err = failed(capsys, ["simulate", "--model", "nocolon"])
    assert err == "model spec must look like provider:model, got 'nocolon'\n"


def test_an_interrupted_mock_interview_is_still_saved(
    bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    async def interrupted(timeout_s: float) -> str | None:
        raise KeyboardInterrupt

    argv = ["mock", "token-budget", "--model", GEMINI, "--db", "m.db", "--no-score"]
    argv += ["--problems-dir", str(ROOT / "content/problems")]
    code = main(argv, connect_exact=connect_with(FakeModel()), next_line=interrupted)
    captured = capsys.readouterr()
    assert (code, captured.err) == (0, "")
    assert re.search(r"\nSession [0-9a-f]{32} is saved\.\n", captured.out)


def test_evaluate_refuses_a_damaged_log(bare: Path, capsys: pytest.CaptureFixture[str]) -> None:
    session_id, db = imported(bare, capsys)
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO events VALUES (?, 999, 'turn', '{}')", (session_id,))
    conn.close()
    err = failed(capsys, evaluate_args(session_id, db))
    assert err == f"session {session_id}, seq 999: stored event is invalid\n"


def test_evaluate_refuses_a_level_with_no_rubric(
    bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session = json.loads(SESSION_FILE.read_text())
    session["meta"]["job_level"] = "mid"
    (bare / "mid.json").write_text(json.dumps(session))
    assert main(["import", "mid.json", "--db", "t.db"]) == 0
    session_id = capsys.readouterr().out.strip()
    err = failed(capsys, evaluate_args(session_id, Path("t.db")))
    assert err == f"{FIX.problem.id} has no mid rubric, the session's job level\n"


def test_evaluate_refuses_a_bad_model_spec(bare: Path, capsys: pytest.CaptureFixture[str]) -> None:
    session_id, db = imported(bare, capsys)
    args = evaluate_args(session_id, db)
    args[args.index("--model") + 1] = "nocolon"
    err = failed(capsys, args)
    assert err == "model spec must look like provider:model, got 'nocolon'\n"


def test_a_missing_key_is_reported_as_a_settings_error(
    bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session_id, db = imported(bare, capsys)
    assert failed(capsys, evaluate_args(session_id, db)) == (
        f"settings error: Value error, no API key is set for gemini (needed by model {GEMINI})\n"
    )


def test_the_module_runs_with_dash_m(bare: Path) -> None:
    argv = [sys.executable, "-m", "interviewloop.cli", "export", "--db", "nope.db", "--out", "o"]
    done = subprocess.run(argv, capture_output=True, text=True, timeout=60)  # noqa: S603
    assert (done.returncode, done.stdout, done.stderr) == (1, "", "no database at nope.db\n")


# What each command accepts, read from the parser and not from --help, whose layout differs between
# Python versions. The order is the order --help lists them in.
COMMANDS = {
    "import": {
        "help": "check a session file and add it to the database",
        "options": [
            {"flags": "session_file", "dest": "session_file", "type": Path, "required": True},
            {"flags": "--db", "dest": "db", "type": Path, "help": "database file"},
        ],
        "one_of": [],
    },
    "export": {
        "help": "write feedback, disputes, problem ids and levels to one file to send",
        "options": [
            {
                "flags": "--out",
                "dest": "out",
                "type": Path,
                "required": True,
                "help": "the file to write",
            },
            {"flags": "--db", "dest": "db", "type": Path, "help": "database file"},
            {
                "flags": "--transcripts",
                "dest": "transcripts",
                "action": "store_true",
                "help": "also include what was said in each interview",
            },
        ],
        "one_of": [],
    },
    "evaluate": {
        "help": "score a session three times and print the report",
        "options": [
            {"flags": "session_id", "dest": "session_id", "required": True},
            {
                "flags": "--model",
                "dest": "model",
                "required": True,
                "help": "provider:model, for example gemini:gemini-3.1-flash-lite",
            },
            {"flags": "--db", "dest": "db", "type": Path, "help": "database file"},
            {
                "flags": "--problem-dir",
                "dest": "problem_dir",
                "type": Path,
                "help": "default content/problems/<id>",
            },
            {
                "flags": "--out",
                "dest": "out",
                "type": Path,
                "help": "also write the report as JSON",
            },
        ],
        "one_of": [],
    },
    "serve": {
        "help": "run the server for the web app on this machine",
        "options": [
            {
                "flags": "--host",
                "dest": "host",
                "default": "127.0.0.1",
                "help": "only 127.0.0.1 is allowed",
            },
            {"flags": "--port", "dest": "port", "default": 8000, "type": int},
            {"flags": "--model", "dest": "model", "help": "provider:model for the interviewer"},
            {"flags": "--db", "dest": "db", "type": Path, "help": "database file"},
            {
                "flags": "--problems-dir",
                "dest": "problems_dir",
                "default": Path("content/problems"),
                "type": Path,
            },
            {
                "flags": "--web-dir",
                "dest": "web_dir",
                "default": Path("web/dist"),
                "type": Path,
                "help": "the built web app",
            },
        ],
        "one_of": [],
    },
    "mock": {
        "help": "sit a mock interview in the terminal",
        "options": [
            {"flags": "problem_id", "dest": "problem_id", "required": True},
            {
                "flags": "--model",
                "dest": "model",
                "required": True,
                "help": "provider:model, used for the interviewer",
            },
            {"flags": "--db", "dest": "db", "type": Path, "help": "database file"},
            {
                "flags": "--problems-dir",
                "dest": "problems_dir",
                "default": Path("content/problems"),
                "type": Path,
            },
            {
                "flags": "--no-score",
                "dest": "no_score",
                "action": "store_true",
                "help": "save the session, do not score it",
            },
        ],
        "one_of": [],
    },
    "simulate": {
        "help": "run scripted candidates against the interviewer",
        "options": [
            {"flags": "--runs", "dest": "runs", "type": int, "help": "scripted runs, default 20"},
            {
                "flags": "--model",
                "dest": "model",
                "help": "provider:model, default the interviewer model",
            },
            {"flags": "--run-id", "dest": "run_id", "help": "resume this run, or name a new one"},
            {
                "flags": "--max-spend-usd",
                "dest": "max_spend_usd",
                "default": 1.0,
                "type": float,
                "help": "stop after this much spend",
            },
            {
                "flags": "--scripts-dir",
                "dest": "scripts_dir",
                "default": Path("fixtures/scripts"),
                "type": Path,
            },
            {
                "flags": "--sessions",
                "dest": "sessions",
                "nargs": "+",
                "default": (),
                "type": Path,
                "metavar": "FILE",
                "help": (
                    "replay these planted or generated sessions, once each, instead of the scripts"
                ),
            },
            {
                "flags": "--problems-dir",
                "dest": "problems_dir",
                "default": Path("content/problems"),
                "type": Path,
            },
            {
                "flags": "--runs-dir",
                "dest": "runs_dir",
                "default": Path("check-runs/simulate"),
                "type": Path,
            },
        ],
        "one_of": [["scripts_dir", "sessions"]],
    },
    "doctor": {
        "help": "say which key is missing or refused and whether the web app is built",
        "options": [
            {
                "flags": "--web-dir",
                "dest": "web_dir",
                "default": Path("web/dist"),
                "type": Path,
                "help": "the built web app",
            },
            {
                "flags": "--offline",
                "dest": "offline",
                "action": "store_true",
                "help": "only check that keys are set, ask no provider",
            },
        ],
        "one_of": [],
    },
    "check": {
        "help": "run the six evaluator checks on a model",
        "options": [
            {"flags": "--model", "dest": "model", "required": True, "help": "provider:model"},
            {"flags": "--run-id", "dest": "run_id", "help": "resume this run, or name a new one"},
            {
                "flags": "--only",
                "dest": "only",
                "nargs": "+",
                "choices": ("planted", "deletion", "padding", "injection", "quotes", "stability"),
                "help": "run only these checks",
            },
            {
                "flags": "--concurrency",
                "dest": "concurrency",
                "default": 1,
                "type": int,
                "help": (
                    "units to run at once. "
                    "Calls are still spaced to the model's requests per minute"
                ),
            },
            {
                "flags": "--yes-spend",
                "dest": "yes_spend",
                "action": "store_true",
                "help": "allow a paid model",
            },
            {"flags": "--fixtures", "dest": "fixtures", "default": Path("fixtures"), "type": Path},
            {
                "flags": "--runs-dir",
                "dest": "runs_dir",
                "default": Path("check-runs"),
                "type": Path,
            },
            {
                "flags": "--limits",
                "dest": "limits",
                "default": Path("check_limits.toml"),
                "type": Path,
            },
        ],
        "one_of": [],
    },
    "review": {
        "help": "check a problem folder against the content rules",
        "options": [
            {"flags": "problem_folder", "dest": "problem_folder", "nargs": "?", "type": Path},
            {
                "flags": "--critic",
                "dest": "critic",
                "help": "provider:model that reads the content",
            },
            {
                "flags": "--faults",
                "dest": "faults",
                "type": Path,
                "help": "measure the critic on these faults",
            },
            {
                "flags": "--yes-spend",
                "dest": "yes_spend",
                "action": "store_true",
                "help": "allow a paid model",
            },
            {
                "flags": "--revise",
                "dest": "revise",
                "action": "store_true",
                "help": "have --writer revise a copy of the folder until --critic finds no error",
            },
            {
                "flags": "--generate",
                "dest": "generate",
                "action": "store_true",
                "help": (
                    "write three planted sessions for the folder's rubric to fixtures/generated/"
                ),
            },
            {
                "flags": "--level",
                "dest": "level",
                "default": "senior",
                "choices": ("mid", "senior"),
                "help": "for --generate",
            },
            {"flags": "--writer", "dest": "writer", "help": "provider:model that writes"},
            {
                "flags": "--verifier",
                "dest": "verifier",
                "help": "provider:model that labels them blind",
            },
            {"flags": "--third", "dest": "third", "help": "provider:model that decides disputes"},
            {
                "flags": "--label",
                "dest": "label",
                "type": Path,
                "help": "label this fixture set blind and compare",
            },
            {
                "flags": "--problems-dir",
                "dest": "problems_dir",
                "default": Path("content/problems"),
                "type": Path,
                "help": "used by --faults",
            },
            {
                "flags": "--runs-dir",
                "dest": "runs_dir",
                "default": Path("check-runs"),
                "type": Path,
            },
            {
                "flags": "--limits",
                "dest": "limits",
                "default": Path("check_limits.toml"),
                "type": Path,
            },
        ],
        "one_of": [],
    },
}


def described(option: argparse.Action) -> dict[str, Any]:
    if option.nargs == 0:
        shown: dict[str, Any] = {"action": "store_true" if option.const is True else "other"}
    else:
        given = {
            "nargs": option.nargs,
            "default": option.default,
            "type": option.type,
            "choices": option.choices,
            "required": option.required,
            "metavar": option.metavar,
        }
        shown = {k: v for k, v in given.items() if v is not None and v is not False}
    if option.help is not None:
        shown["help"] = option.help
    flags = ", ".join(option.option_strings) or option.dest
    return {"flags": flags, "dest": option.dest, **shown}


def test_every_command_keeps_its_options_defaults_choices_and_help() -> None:
    parser = _parser()
    (commands,) = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    helps = {c.dest: c.help for c in commands._choices_actions}
    found = {
        name: {
            "help": helps[name],
            "options": [
                described(a) for a in sub._actions if not isinstance(a, argparse._HelpAction)
            ],
            "one_of": [[a.dest for a in g._group_actions] for g in sub._mutually_exclusive_groups],
        }
        for name, sub in commands.choices.items()
    }
    assert (parser.prog, commands.dest, commands.required) == ("interviewloop", "command", True)
    assert list(found) == list(COMMANDS)
    assert found == COMMANDS


class Down:
    """A model that fails every call. A report is still printed, with the run's spend."""

    spec = GEMINI

    def __init__(self) -> None:
        self.calls = 0

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.calls += 1
        raise ProviderServerError()

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover


@pytest.mark.parametrize(
    "argv",
    [
        ["evaluate", "SESSION", "--db", "test.db", "--problem-dir", str(PROBLEM_DIR)],
        ["check", "--only", "padding", "--fixtures", str(ROOT / "fixtures")],
        ["review", str(ROOT / "content/problems/token-budget"), "--critic", GEMINI],
        ["review", "--label", str(ROOT / "fixtures"), "--verifier", GEMINI],
    ],
    ids=["evaluate", "check", "review-critic", "review-label"],
)
def test_a_report_says_what_the_run_and_the_month_have_spent(
    bare: Path, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    (bare / "content").symlink_to(ROOT / "content")
    (bare / "limits.toml").write_text(
        f'[models."{GEMINI}"]\nrequests_per_minute = 600000\nrequests_per_day = 500\n'
    )
    if argv[0] == "evaluate":
        session_id, _ = imported(bare, capsys)
        argv = [session_id if arg == "SESSION" else arg for arg in argv] + ["--model", GEMINI]
    else:
        argv = [*argv, "--limits", "limits.toml"]
        if argv[0] == "check":
            argv += ["--model", GEMINI]
    model = Down()

    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(model, lambda: 1.5 if model.calls else 1.25, 30.0)

    main(argv, connect=connect, connect_exact=connect)

    out = capsys.readouterr().out
    assert "Paid spend this run $0.2500. Month so far $1.5000 of $30.00." in out
