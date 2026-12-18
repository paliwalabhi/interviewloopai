import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fake_model import PROBLEM_DIR, SESSION_FILE, FakeModel, load_fixture, with_quote

from interviewloop.cli import Connection, main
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
