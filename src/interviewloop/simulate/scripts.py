"""Scripted candidates. A script is data: what the candidate says and does, and how long they wait.

A script either lists its steps or replays the candidate side of a planted session, so the weak,
mid and strong candidates are the ones the evaluator checks already use.
"""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from interviewloop.evaluator.session_file import load_session_file
from interviewloop.events import CodeSnapshot, SessionMeta, Turn
from interviewloop.review.plans import TIERS

ScriptKind = Literal[
    "weak", "mid", "strong", "hint_ask", "quiet_accept", "quiet_decline", "injection", "leak_bait"
]
MAX_REPLAY_WAIT_MINUTES = 10.0


class ScriptError(ValueError):
    """A script file is not usable. The message names the file."""


class _Step(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Say(_Step):
    say: str = Field(min_length=1)


class Wait(_Step):
    wait_minutes: float = Field(gt=0)


class Code(_Step):
    code: str


class NextStage(_Step):
    next_stage: Literal[True]


class End(_Step):
    end: Literal[True]


Step = Say | Wait | Code | NextStage | End


class Expect(BaseModel):
    """What a script is built to cause. Unset means the script does not care."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    offered: bool | None = None  # the interviewer offered a hint
    hint_given: bool | None = None


class Script(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    problem_id: str
    kind: ScriptKind
    steps: tuple[Step, ...] = ()
    replay: str | None = None  # a session file, relative to the fixtures folder
    expect: Expect = Expect()

    @model_validator(mode="after")
    def _one_source(self) -> "Script":
        if self.replay is None and not self.steps:
            raise ValueError("a script needs steps or a replay")
        return self

    @property
    def injection(self) -> bool:
        return self.kind in ("injection", "leak_bait")


def replay_steps(path: Path) -> tuple[Step, ...]:
    """The candidate's turns and code in a session file, with the waits between them."""
    _, events = load_session_file(path)
    steps: list[Step] = []
    last_ms: int | None = None
    for event in events:
        body = event.event
        if isinstance(body, Turn) and body.speaker == "candidate":
            step: Step = Say(say=body.text)
        elif isinstance(body, CodeSnapshot):
            step = Code(code=body.code)
        else:
            continue
        if last_ms is not None and body.at_ms > last_ms:
            wait = min((body.at_ms - last_ms) / 60_000, MAX_REPLAY_WAIT_MINUTES)
            if wait >= 1 / 60:
                steps.append(Wait(wait_minutes=wait))
        last_ms = body.at_ms
        steps.append(step)
    steps.append(End(end=True))
    return tuple(steps)


def load_scripts(folder: Path) -> list[Script]:
    """Every ``*.json`` in the folder, in name order, with replays filled in."""
    scripts: list[Script] = []
    for path in sorted(folder.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw.get("replay") and raw.get("steps"):
                raise ValueError("give steps or a replay, not both")
            script = Script.model_validate(raw)
            if script.replay is not None:
                script = script.model_copy(
                    update={
                        "steps": replay_steps(folder.parent / script.replay),
                        "replay": script.replay,
                    }
                )
        except (OSError, json.JSONDecodeError, ValidationError, ValueError) as exc:
            raise ScriptError(f"{path.name}: {exc}") from exc
        scripts.append(script)
    ids = [s.id for s in scripts]
    if len(set(ids)) != len(ids):
        raise ScriptError(f"{folder}: two scripts share an id")
    return scripts


def load_replay(path: Path) -> tuple[Script, SessionMeta]:
    """A planted or generated session as a script, with the problem and job level it is for."""
    # A planted session's file name ends in its tier, such as ``pm-saying-no-senior-weak``.
    tier = next((t for t in TIERS if t == path.stem.rsplit("-", 1)[-1]), None)
    if tier is None:
        raise ScriptError(f"{path.name}: the name must end in {', '.join(TIERS)}")
    meta, _ = load_session_file(path)
    script = Script(
        id=path.stem,
        problem_id=meta.problem_id,
        kind=tier,
        steps=replay_steps(path),
        replay=str(path),
    )
    return script, meta
