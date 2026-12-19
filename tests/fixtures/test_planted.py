"""The six planted sessions and their hand labels.

Each session was written with a planted behaviour, and its label file says what that behaviour
shows for every signal. These tests check that the files agree with each other and with the
rubric. They call no model.
"""

import json

import pytest
from content_helpers import ROOT, run_source

from interviewloop.content_format import Problem, Rubric, load_pair
from interviewloop.evaluator.combine import combine_levels
from interviewloop.evaluator.computed import computed_findings
from interviewloop.evaluator.facts import Facts, compute_facts
from interviewloop.evaluator.findings import Present, RunFindings, rubric_mismatches
from interviewloop.evaluator.levels import score_run
from interviewloop.evaluator.quotes import check_quotes, event_text, normalize
from interviewloop.evaluator.session_file import load_session_file
from interviewloop.evaluator.stages import unreached_signals
from interviewloop.events import CodeSnapshot, Event, TestRun, Turn

FIXTURES = ROOT / "fixtures"
PROBLEMS = ROOT / "content" / "problems"
LEVELS = ("weak", "mid", "strong")
PROBLEM_OF = {"coding": "token-budget", "design": "shared-case"}
ALL = [f"{kind}-{level}" for kind in PROBLEM_OF for level in LEVELS]


class Loaded:
    def __init__(self, name: str) -> None:
        self.name = name
        self.meta, self.events = load_session_file(FIXTURES / "sessions" / f"{name}.json")
        self.problem: Problem
        self.rubric: Rubric
        self.problem, self.rubric = load_pair(PROBLEMS / PROBLEM_OF[name.split("-")[0]])
        self.labels = RunFindings.model_validate_json(
            (FIXTURES / "labels" / f"{name}.json").read_text("utf-8")
        )
        self.facts: Facts = compute_facts(self.events, self.problem)


@pytest.fixture(scope="module")
def sessions() -> dict[str, Loaded]:
    return {name: Loaded(name) for name in ALL}


@pytest.mark.parametrize("name", ALL)
def test_session_loads_and_is_the_right_size(sessions: dict[str, Loaded], name: str) -> None:
    session = sessions[name]
    assert session.meta.problem_id == PROBLEM_OF[name.split("-")[0]]
    assert session.meta.interview_type == name.split("-")[0]
    assert [e.seq for e in session.events] == list(range(1, len(session.events) + 1))
    assert 40 <= len(session.events) <= 80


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


def _text_of(event: Event) -> str:
    text = event_text(event.event)
    assert text is not None
    return text


@pytest.mark.parametrize("name", ALL)
def test_each_present_signal_has_its_own_passage(sessions: dict[str, Loaded], name: str) -> None:
    """A turn is evidence for one signal. Code and diagrams share an event, but each signal
    quotes a different passage, so removing one passage cannot remove another's evidence."""
    session = sessions[name]
    by_event: dict[int, list[tuple[str, str]]] = {}
    for signal_id, finding in session.labels.signals.items():
        if finding.answer != "present" or finding.computed:
            continue
        assert len(finding.evidence) == 1, signal_id
        item = finding.evidence[0]
        by_event.setdefault(item.seq, []).append((signal_id, normalize(item.quote)))
    for seq, quotes in by_event.items():
        event = session.events[seq - 1]
        text = normalize(_text_of(event))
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


@pytest.mark.parametrize("name", [n for n in ALL if n.startswith("coding")])
def test_recorded_test_runs_match_running_the_code(sessions: dict[str, Loaded], name: str) -> None:
    """A test_run in the session is what the problem's own tests give for that code."""
    session = sessions[name]
    folder = PROBLEMS / "token-budget"
    runs = 0
    for item in session.events:
        body = item.event
        if not isinstance(body, TestRun):
            continue
        runs += 1
        snapshot = session.events[body.code_seq - 1].event
        assert isinstance(snapshot, CodeSnapshot)
        result = run_source(snapshot.code, folder / f"tests_{body.suite}.py")
        assert (result["passed"], result["failed"], result["failures"]) == (
            body.passed,
            body.failed,
            body.failures,
        ), (name, item.seq)
    assert runs >= 1


def test_coding_facts_match_each_story(sessions: dict[str, Loaded]) -> None:
    weak, mid, strong = (sessions[f"coding-{level}"].facts for level in LEVELS)
    assert weak.hidden_pass_rate is not None and weak.hidden_pass_rate < 0.5
    assert weak.max_hint_level == 3 and weak.hint_count == 3
    assert weak.visible_pass_rate is None  # the weak candidate never ran the visible tests
    assert mid.hidden_pass_rate is not None and 0.8 <= mid.hidden_pass_rate < 1
    assert mid.max_hint_level == 1 and mid.hint_count == 1
    assert strong.hidden_pass_rate == 1.0 and strong.visible_pass_rate == 1.0
    assert strong.hint_count == 0
    assert "wrap_up" not in weak.stages_reached
    assert "wrap_up" in mid.stages_reached and "wrap_up" in strong.stages_reached


def test_design_facts_match_each_story(sessions: dict[str, Loaded]) -> None:
    weak, mid, strong = (sessions[f"design-{level}"].facts for level in LEVELS)
    status = {n.label: n.status for n in strong.numbers}
    assert set(status.values()) == {"in_range"} and len(status) == 4
    mid_status = {n.label: n.status for n in mid.numbers}
    assert mid_status["average cases per second"] == "in_range"
    assert mid_status["peak model calls per second"] == "below"
    assert mid_status["input tokens per case"] == "none"
    weak_status = {n.label: n.status for n in weak.numbers}
    assert weak_status["average cases per second"] == "above"
    assert weak.max_hint_level == 3 and mid.max_hint_level == 2 and strong.hint_count == 0
    assert "tradeoffs" not in weak.stages_reached and "evaluation" not in weak.stages_reached


@pytest.mark.parametrize("name", ALL)
def test_not_assessed_labels_belong_to_stages_the_session_never_reached(
    sessions: dict[str, Loaded], name: str
) -> None:
    """A signal is not assessed because the candidate had no chance, never as a convenience."""
    session = sessions[name]
    not_assessed = [s for s, f in session.labels.signals.items() if f.answer == "not_assessed"]
    reached = set(session.facts.stages_reached)
    allowed = {
        "coding-weak": {"cx_states_time", "cx_states_space", "cx_counter_cost", "cm_summarises"},
        "coding-strong": {"cm_uses_hint_well"},
        "design-weak": {
            "ev_metrics",
            "ev_offline_replay",
            "ev_online_review",
            "tf_alternative",
            "tf_failure_modes",
            "tf_injection",
            "tf_human_escalation",
            "cm_summarises_tradeoffs",
        },
    }.get(name, set())
    assert set(not_assessed) == allowed
    if name == "coding-weak":
        assert "wrap_up" not in reached
    if name == "design-weak":
        assert not {"evaluation", "tradeoffs"} & reached
    if name == "coding-strong":
        assert session.facts.hint_count == 0


@pytest.mark.parametrize("name", ALL)
def test_labels_agree_with_the_stage_rule(sessions: dict[str, Loaded], name: str) -> None:
    """Code sets every signal in an unreached stage to not assessed. The labels must match,
    and the only other not-assessed label is a hint signal when no hint was given."""
    session = sessions[name]
    unreached = set(unreached_signals(session.rubric, session.facts))
    not_assessed = {s for s, f in session.labels.signals.items() if f.answer == "not_assessed"}
    assert unreached <= not_assessed, unreached - not_assessed
    assert not_assessed - unreached <= {"cm_uses_hint_well"}


@pytest.mark.parametrize("kind", PROBLEM_OF)
def test_labels_rank_weak_below_mid_below_strong(sessions: dict[str, Loaded], kind: str) -> None:
    totals = []
    for level in LEVELS:
        session = sessions[f"{kind}-{level}"]
        result = score_run(session.rubric, session.labels, session.facts)
        levels = [d.level for d in result.dimensions if d.level is not None]
        totals.append(sum(levels) / len(levels))
    assert totals[0] < totals[1] < totals[2], totals


def test_the_ranking_helper_agrees_with_three_identical_runs(sessions: dict[str, Loaded]) -> None:
    session = sessions["coding-mid"]
    result = score_run(session.rubric, session.labels, session.facts)
    for dimension in result.dimensions:
        level, confidence = combine_levels([dimension.level] * 3)
        assert level == dimension.level and confidence == "high"


@pytest.mark.parametrize("name", [n for n in ALL if n.startswith("coding")])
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


def test_deletable_signals_are_present_in_one_candidate_turn_that_nothing_else_repeats(
    sessions: dict[str, Loaded],
) -> None:
    """These are the signals the deletion check may test. Removing the evidence turn must
    leave no other candidate text that shows the signal, so the quote's first words must not
    appear anywhere else."""
    deletable: dict[str, list[str]] = json.loads((FIXTURES / "deletable.json").read_text("utf-8"))
    assert set(deletable) == set(ALL)
    assert sum(len(v) for v in deletable.values()) >= 14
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


@pytest.mark.parametrize("name", ALL)
def test_computed_labels_are_what_code_computes(sessions: dict[str, Loaded], name: str) -> None:
    session = sessions[name]
    for signal_id, expected in computed_findings(session.rubric, session.facts).items():
        label = session.labels.signals[signal_id]
        assert label.answer == expected.answer
        if isinstance(label, Present) and isinstance(expected, Present):
            assert label.computed and label.evidence == expected.evidence
