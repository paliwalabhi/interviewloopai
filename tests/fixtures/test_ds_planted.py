"""The 18 planted data scientist sessions and their hand labels.

For each of the three data scientist problems and each of its two rubrics (mid-level and
senior) there is a weak, a mid and a strong session, written by
`fixtures/data-scientist/make_sessions.py` from a planted story. These tests check that the
files agree with each other, with the story script, with the problem's own tests and with the
rubric of the session's job level. They call no model.
"""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
from content_helpers import ROOT, run_source

from interviewloop.content_format import Problem, Rubric, load_candidate_files, load_problem_rubrics
from interviewloop.evaluator.computed import computed_findings
from interviewloop.evaluator.facts import Facts, compute_facts
from interviewloop.evaluator.findings import Present, RunFindings, rubric_mismatches
from interviewloop.evaluator.levels import score_run
from interviewloop.evaluator.quotes import check_quotes, event_text, normalize
from interviewloop.evaluator.session_file import load_session_file
from interviewloop.evaluator.stages import unreached_signals
from interviewloop.events import CodeSnapshot, TestRun, Turn

FIXTURES = ROOT / "fixtures" / "data-scientist"
PROBLEMS = ROOT / "content" / "problems"
PROBLEM_IDS = ("ds-second-week", "ds-checkout-test", "ds-test-conversion")
CODED = ("ds-second-week", "ds-test-conversion")
# The one signal a session may leave not assessed outside an unreached stage: it asks how a hint
# was used, so it is not assessed when no hint was given.
HINT_SIGNAL = "cm_uses_hint_well"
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
def test_each_present_signal_has_its_own_passage(sessions: dict[str, Loaded], name: str) -> None:
    """A turn is evidence for one signal. Code shares a snapshot, but each signal quotes a
    different passage of it, so removing one passage cannot remove another's evidence."""
    session = sessions[name]
    by_event: dict[int, list[tuple[str, str]]] = {}
    for signal_id, finding in session.labels.signals.items():
        if finding.answer != "present" or finding.computed:
            continue
        assert len(finding.evidence) == 1, signal_id
        item = finding.evidence[0]
        body = session.events[item.seq - 1].event
        assert isinstance(body, Turn | CodeSnapshot), signal_id
        by_event.setdefault(item.seq, []).append((signal_id, normalize(item.quote)))
    for seq, quotes in by_event.items():
        event = session.events[seq - 1]
        text = event_text(event.event)
        assert text is not None
        text = normalize(text)
        if isinstance(event.event, Turn):
            assert len(quotes) == 1, (seq, quotes)
        spans = []
        for signal_id, quote in quotes:
            assert text.count(quote) == 1, (signal_id, quote)
            start = text.index(quote)
            spans.append((start, start + len(quote), signal_id))
        spans.sort()
        for (_, end, first), (start, _, second) in zip(spans, spans[1:], strict=False):
            assert end <= start, (first, second)


@pytest.mark.parametrize("name", [n for n in ALL if n.startswith(CODED)])
def test_code_labels_cite_the_final_snapshot(sessions: dict[str, Loaded], name: str) -> None:
    """The questions ask about the final code, so code evidence must come from it."""
    session = sessions[name]
    assert session.facts.final_code_seq is not None
    for signal_id, finding in session.labels.signals.items():
        if finding.answer != "present" or finding.computed:
            continue
        for item in finding.evidence:
            if isinstance(session.events[item.seq - 1].event, CodeSnapshot):
                assert item.seq == session.facts.final_code_seq, (signal_id, item.seq)


@pytest.mark.parametrize("name", [n for n in ALL if n.startswith(CODED)])
def test_recorded_test_runs_match_running_the_code(sessions: dict[str, Loaded], name: str) -> None:
    """A test_run in the session is what the problem's own tests give for that code."""
    session = sessions[name]
    folder = PROBLEMS / session.problem_id
    files = load_candidate_files(folder, session.problem.interview_type)
    runs = 0
    for item in session.events:
        body = item.event
        if not isinstance(body, TestRun):
            continue
        runs += 1
        snapshot = session.events[body.code_seq - 1].event
        assert isinstance(snapshot, CodeSnapshot)
        language = "sql" if snapshot.language == "sql" else "python"
        result = run_source(
            snapshot.code, folder / f"tests_{body.suite}.py", language, files.data_sql or ""
        )
        assert result["error"] is None, (name, item.seq, result["error"])
        assert (result["passed"], result["failed"], result["failures"]) == (
            body.passed,
            body.failed,
            body.failures,
        ), (name, item.seq)
    assert runs >= 1


@pytest.mark.parametrize("name", ALL)
def test_computed_labels_are_what_code_computes(sessions: dict[str, Loaded], name: str) -> None:
    session = sessions[name]
    for signal_id, expected in computed_findings(session.rubric, session.facts).items():
        label = session.labels.signals[signal_id]
        assert label.answer == expected.answer
        if isinstance(label, Present) and isinstance(expected, Present):
            assert label.computed and label.evidence == expected.evidence


@pytest.mark.parametrize("name", ALL)
def test_not_assessed_is_exactly_the_signals_of_stages_never_reached(
    sessions: dict[str, Loaded], name: str
) -> None:
    """Not assessed means an unreached stage, or the hint signal of a session with no hint."""
    session = sessions[name]
    unreached = set(unreached_signals(session.rubric, session.facts))
    has_hint_signal = any(s.id == HINT_SIGNAL for s in session.rubric.signals)
    if has_hint_signal and session.facts.hint_count == 0:
        unreached.add(HINT_SIGNAL)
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
    """Every signal but the hint signal, which a candidate with no hint cannot show."""
    session = sessions[f"{kind}-strong"]
    answers = {s: f.answer for s, f in session.labels.signals.items() if s != HINT_SIGNAL}
    assert set(answers.values()) == {"present"}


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
            assert isinstance(session.events[item.seq - 1].event, Turn), (name, signal_id)
            opening = " ".join(normalize(item.quote).split()[:4])
            for other in session.events:
                text = event_text(other.event)
                if other.seq != item.seq and text is not None:
                    assert opening not in normalize(text), (name, signal_id, other.seq)


@pytest.mark.parametrize("name", [n for n in ALL if n.startswith(CODED)])
def test_each_coded_story_has_its_tier_of_correctness(
    sessions: dict[str, Loaded], name: str
) -> None:
    """The weak candidate passes under half the hidden tests, needs the third hint, and so meets
    both caps. The mid candidate passes most of them, and the strong one passes all."""
    session = sessions[name]
    rate = session.facts.hidden_pass_rate
    assert rate is not None
    if session.tier == "weak":
        assert rate < 0.5 and session.facts.max_hint_level == 3
    elif session.tier == "mid":
        assert 0.5 <= rate < 1
    else:
        assert rate == 1.0 and session.facts.visible_pass_rate == 1.0
