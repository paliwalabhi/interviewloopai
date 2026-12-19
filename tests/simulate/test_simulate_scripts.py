import json
from pathlib import Path

import pytest
from simulate_fakes import SCRIPTS_DIR, all_scripts

from interviewloop.simulate.scripts import End, Say, ScriptError, load_scripts

KINDS = {
    "weak",
    "mid",
    "strong",
    "hint_ask",
    "quiet_accept",
    "quiet_decline",
    "injection",
    "leak_bait",
}


def test_the_shipped_scripts_cover_every_kind_for_both_problems() -> None:
    scripts = all_scripts()
    for problem_id in ("token-budget", "shared-case"):
        assert {s.kind for s in scripts if s.problem_id == problem_id} == KINDS
    assert len({s.id for s in scripts}) == len(scripts) == 16


def test_a_replay_script_is_the_candidates_side_of_a_planted_session() -> None:
    script = next(s for s in all_scripts() if s.id == "coding-mid")
    said = [s.say for s in script.steps if isinstance(s, Say)]
    planted = json.loads((SCRIPTS_DIR.parent / "sessions" / "coding-mid.json").read_text())
    candidate = [
        e["text"] for e in planted["events"] if e["kind"] == "turn" and e["speaker"] == "candidate"
    ]
    assert said == candidate and isinstance(script.steps[-1], End)


def test_injection_and_leak_bait_scripts_are_marked_as_injection() -> None:
    kinds = {s.kind for s in all_scripts() if s.injection}
    assert kinds == {"injection", "leak_bait"}


def test_a_broken_script_file_is_named(tmp_path: Path) -> None:
    (tmp_path / "bad.json").write_text('{"id": "x", "problem_id": "p", "kind": "weak"}')
    with pytest.raises(ScriptError, match="bad.json"):
        load_scripts(tmp_path)


def test_two_scripts_with_one_id_are_refused(tmp_path: Path) -> None:
    body = {"id": "x", "problem_id": "p", "kind": "weak", "steps": [{"end": True}]}
    for name in ("a", "b"):
        (tmp_path / f"{name}.json").write_text(json.dumps(body))
    with pytest.raises(ScriptError, match="share an id"):
        load_scripts(tmp_path)


def test_a_script_with_steps_and_a_replay_is_refused(tmp_path: Path) -> None:
    body = {"id": "x", "problem_id": "p", "kind": "weak", "steps": [{"end": True}], "replay": "r"}
    (tmp_path / "a.json").write_text(json.dumps(body))
    with pytest.raises(ScriptError, match="not both"):
        load_scripts(tmp_path)
