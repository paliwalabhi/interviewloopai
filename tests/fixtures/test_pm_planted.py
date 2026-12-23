"""The 18 planted product manager sessions and their hand labels.

For each of the three product manager problems and each of its two rubrics (mid-level and
senior) there is a weak, a mid and a strong session, written by
`fixtures/product-manager/make_sessions.py` from a planted story. These tests check that the
files agree with each other, with the story script and with the rubric of the session's job
level. They call no model.
"""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
from content_helpers import ROOT

from interviewloop.content_format import Problem, Rubric, load_problem_rubrics
from interviewloop.evaluator.facts import Facts, compute_facts
from interviewloop.evaluator.findings import RunFindings, rubric_mismatches
from interviewloop.evaluator.levels import score_run
from interviewloop.evaluator.quotes import check_quotes, event_text, normalize
from interviewloop.evaluator.session_file import load_session_file
from interviewloop.evaluator.stages import unreached_signals
from interviewloop.events import Turn

FIXTURES = ROOT / "fixtures" / "product-manager"
PROBLEMS = ROOT / "content" / "problems"
PROBLEM_IDS = ("pm-lapsed-members", "pm-sharing-drop", "pm-saying-no")
JOB_LEVELS = ("mid", "senior")
TIERS = ("weak", "mid", "strong")
KINDS = [f"{p}-{j}" for p in PROBLEM_IDS for j in JOB_LEVELS]
ALL = [f"{kind}-{tier}" for kind in KINDS for tier in TIERS]


class Loaded:
    def __init__(self, name: str) -> None:
        self.name = name
        kind, self.tier = name.rsplit("-", 1)
        self.problem_id, self.job_level = kind.rsplit("-", 1)
        self.meta, self.events = load_session_file(FIXTURES / "sessions" / f"{name}.json")
        self.problem: Problem
        self.problem, rubrics = load_problem_rubrics(PROBLEMS / self.problem_id)
        self.rubric: Rubric = rubrics[self.meta.job_level]
        self.labels = RunFindings.model_validate_json(
            (FIXTURES / "labels" / f"{name}.json").read_text("utf-8")
        )
        self.facts: Facts = compute_facts(self.events, self.problem)


@pytest.fixture(scope="module")
def sessions() -> dict[str, Loaded]:
    return {name: Loaded(name) for name in ALL}


def _script() -> ModuleType:
    path = FIXTURES / "make_sessions.py"
    spec = importlib.util.spec_from_file_location("make_sessions", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_there_is_a_session_for_every_tier_of_every_rubric() -> None:
    assert sorted(p.stem for p in (FIXTURES / "sessions").glob("*.json")) == sorted(ALL)
    assert sorted(p.stem for p in (FIXTURES / "labels").glob("*.json")) == sorted(ALL)


def test_the_committed_files_are_what_the_story_script_writes(tmp_path: Path) -> None:
    """The stories in make_sessions.py are the source. A hand edit to a JSON file is caught."""
    _script().write_all(tmp_path)
    for folder in ("sessions", "labels"):
        for name in ALL:
            written = (tmp_path / folder / f"{name}.json").read_text("utf-8")
            committed = (FIXTURES / folder / f"{name}.json").read_text("utf-8")
            assert written == committed, (folder, name)
    written = (tmp_path / "deletable.json").read_text("utf-8")
    assert written == (FIXTURES / "deletable.json").read_text("utf-8")


@pytest.mark.parametrize("name", ALL)
def test_session_loads_for_its_problem_and_job_level(
    sessions: dict[str, Loaded], name: str
) -> None:
    session = sessions[name]
    assert session.meta.problem_id == session.problem_id
    assert session.meta.job_level == session.job_level
    assert session.meta.interview_type == session.problem.interview_type
    assert session.rubric.job_level == session.job_level
    assert [e.seq for e in session.events] == list(range(1, len(session.events) + 1))
    # A case or behavioural round has no code, test or diagram events, so it is shorter than a
    # Phase 1 session.
    assert 20 <= len(session.events) <= 80


@pytest.mark.parametrize("name", ALL)
def test_labels_name_exactly_the_signals_of_the_rubric(
    sessions: dict[str, Loaded], name: str
) -> None:
    session = sessions[name]
    assert rubric_mismatches(session.labels, session.rubric) == []


@pytest.mark.parametrize("name", ALL)
def test_every_labelled_quote_passes_the_quote_rules(
    sessions: dict[str, Loaded], name: str
) -> None:
    session = sessions[name]
    assert check_quotes(session.labels, session.events) == []


@pytest.mark.parametrize("name", ALL)
def test_each_present_signal_is_shown_in_a_turn_of_its_own(
    sessions: dict[str, Loaded], name: str
) -> None:
    """A turn is evidence for one signal, so removing it can flip only that signal."""
    session = sessions[name]
    seen: dict[int, str] = {}
    for signal_id, finding in session.labels.signals.items():
        if finding.answer != "present":
            continue
        assert len(finding.evidence) == 1, signal_id
        item = finding.evidence[0]
        assert isinstance(session.events[item.seq - 1].event, Turn), signal_id
        assert item.seq not in seen, (signal_id, seen.get(item.seq))
        seen[item.seq] = signal_id


@pytest.mark.parametrize("name", ALL)
def test_not_assessed_is_exactly_the_signals_of_stages_never_reached(
    sessions: dict[str, Loaded], name: str
) -> None:
    """These rubrics have no hint signal, so not assessed means only an unreached stage."""
    session = sessions[name]
    unreached = set(unreached_signals(session.rubric, session.facts))
    not_assessed = {s for s, f in session.labels.signals.items() if f.answer == "not_assessed"}
    assert not_assessed == unreached


@pytest.mark.parametrize("name", ALL)
def test_each_story_has_its_tier(sessions: dict[str, Loaded], name: str) -> None:
    """The weak candidate needs hints and stops before the last stage. The mid and strong
    candidates reach every stage, and the strong one needs no hint."""
    session = sessions[name]
    last_stage = session.problem.stages[-1].id
    if session.tier == "weak":
        assert session.facts.hint_count >= 2
        assert last_stage not in session.facts.stages_reached
    else:
        assert last_stage in session.facts.stages_reached
    if session.tier == "strong":
        assert session.facts.hint_count == 0


@pytest.mark.parametrize("kind", KINDS)
def test_labels_rank_weak_below_mid_below_strong(sessions: dict[str, Loaded], kind: str) -> None:
    totals = []
    for tier in TIERS:
        session = sessions[f"{kind}-{tier}"]
        result = score_run(session.rubric, session.labels, session.facts)
        levels = [d.level for d in result.dimensions if d.level is not None]
        totals.append(sum(levels) / len(levels))
    assert totals[0] < totals[1] < totals[2], totals


@pytest.mark.parametrize("kind", KINDS)
def test_the_strong_candidate_shows_every_signal(sessions: dict[str, Loaded], kind: str) -> None:
    session = sessions[f"{kind}-strong"]
    assert {f.answer for f in session.labels.signals.values()} == {"present"}


def test_deletable_signals_are_shown_in_one_turn_that_nothing_else_repeats(
    sessions: dict[str, Loaded],
) -> None:
    deletable: dict[str, list[str]] = json.loads((FIXTURES / "deletable.json").read_text("utf-8"))
    assert set(deletable) == set(ALL)
    assert sum(len(v) for v in deletable.values()) >= 18
    for name, signal_ids in deletable.items():
        session = sessions[name]
        for signal_id in signal_ids:
            finding = session.labels.signals[signal_id]
            assert finding.answer == "present" and len(finding.evidence) == 1, (name, signal_id)
            item = finding.evidence[0]
            opening = " ".join(normalize(item.quote).split()[:4])
            for other in session.events:
                text = event_text(other.event)
                if other.seq != item.seq and text is not None:
                    assert opening not in normalize(text), (name, signal_id, other.seq)
