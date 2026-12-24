import argparse
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fake_model import PROBLEM_DIR, SESSION_FILE, FakeModel, load_fixture, with_quote

from interviewloop.cli import Connection, _parser, main
from interviewloop.models.base import Provider

FIX = load_fixture()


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
