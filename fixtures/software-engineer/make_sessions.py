# ruff: noqa: E501  (the stories are sentences a candidate says, kept whole on one line)
"""Write the software engineer planted sessions and their labels (docs/planted-sessions.md).

Run from the repository root: `uv run python fixtures/software-engineer/make_sessions.py`. The output
is committed, and a test checks that it is what this script writes.

Each story below plants a behaviour. A candidate turn that shows a signal names that signal and
the words that show it, and a code snapshot names the signals its code shows and the passage
for each, so the label comes from the planted behaviour, never from reading the session
afterwards. Every other signal of the rubric is listed as absent with a reason, belongs to a
stage the session never reached, or is the hint signal of a session with no hint, and is not
assessed. The script stops if a story leaves a signal out, names one its rubric does not have,
or tags a signal twice.

A test run records what the problem's own tests give for the code, by running them with
`tools/problem_runner/run_suite.py`, so a recorded result can never disagree with the code. The
signal that code answers from the test runs is labelled as code labels it.

The owner reviews every label before any model is run against them.
"""

import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from interviewloop.content_format import (  # noqa: E402
    Rubric,
    load_candidate_files,
    load_problem_rubrics,
)

OUT = Path(__file__).resolve().parent
PROBLEMS = ROOT / "content" / "problems"
HINT_SIGNAL = "cm_uses_hint_well"


class StoryError(ValueError):
    """A story and its rubric do not agree."""


def _load_runner() -> Any:
    path = ROOT / "tools" / "problem_runner" / "run_suite.py"
    spec = importlib.util.spec_from_file_location("run_suite", path)
    if spec is None or spec.loader is None:
        raise StoryError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RUNNER = _load_runner()


@dataclass(frozen=True)
class I:  # noqa: E742
    """An interviewer turn."""

    text: str


@dataclass(frozen=True)
class C:
    """A candidate turn, and the one signal it shows, if any, with the words that show it."""

    text: str
    signal: str | None = None
    quote: str | None = None


@dataclass(frozen=True)
class S:
    """The session enters a stage."""

    stage: str


@dataclass(frozen=True)
class H:
    """The interviewer gives the problem's hint at this level."""

    level: int


@dataclass(frozen=True)
class Code:
    """The candidate's code at this point, and the signals it shows, each with its passage."""

    code: str
    shows: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Run:
    """The candidate runs a suite of the problem's tests on their latest code."""

    suite: str


Step = I | C | S | H | Code | Run


@dataclass(frozen=True)
class Story:
    problem: str
    job_level: str
    tier: str
    started_at: str
    steps: tuple[Step, ...]
    absent: dict[str, str]
    deletable: tuple[str, ...] = field(default=())

    @property
    def name(self) -> str:
        return f"{self.problem}-{self.job_level}-{self.tier}"


def _duration_ms(step: Step) -> int:
    if isinstance(step, C):
        return 8_000 + 400 * len(step.text.split())
    if isinstance(step, I):
        return 5_000 + 350 * len(step.text.split())
    if isinstance(step, H):
        return 15_000
    if isinstance(step, Code):
        return 60_000 + 1_000 * len(step.code.splitlines())
    return 5_000


def build(story: Story) -> tuple[dict[str, object], dict[str, object]]:
    problem, rubrics = load_problem_rubrics(PROBLEMS / story.problem)
    rubric: Rubric = rubrics[story.job_level]  # type: ignore[index]
    files = load_candidate_files(PROBLEMS / story.problem, problem.interview_type)
    language = "sql" if files.data_sql is not None else "python"
    hints = {h.level: h.text for h in problem.hints}
    welcome = (
        f"Welcome. Today's question: {problem.statement.strip()} "
        "Take a moment, and tell me how you would like to go about it."
    )
    events: list[dict[str, object]] = [
        {"kind": "turn", "speaker": "interviewer", "text": welcome, "at_ms": 5_000}
    ]
    at_ms = 25_000
    reached: set[str] = set()
    tagged: dict[str, dict[str, object]] = {}
    hint_count = 0
    last_code: tuple[int, str] | None = None
    visible_runs: list[int] = []

    def tag(signal_id: str, quote: str, text: str) -> None:
        if quote not in text:
            raise StoryError(f"{story.name}: quote for {signal_id} is not in its event")
        if signal_id in tagged:
            raise StoryError(f"{story.name}: {signal_id} is tagged twice")
        tagged[signal_id] = {
            "answer": "present",
            "evidence": [{"seq": len(events), "quote": quote}],
        }

    for step in story.steps:
        if isinstance(step, S):
            reached.add(step.stage)
            events.append({"kind": "phase_entered", "phase": step.stage, "at_ms": at_ms})
        elif isinstance(step, H):
            hint_count += 1
            events.append(
                {"kind": "hint", "level": step.level, "text": hints[step.level], "at_ms": at_ms}
            )
        elif isinstance(step, I):
            events.append(
                {"kind": "turn", "speaker": "interviewer", "text": step.text, "at_ms": at_ms}
            )
        elif isinstance(step, C):
            events.append(
                {"kind": "turn", "speaker": "candidate", "text": step.text, "at_ms": at_ms}
            )
            if step.signal is not None:
                tag(step.signal, step.quote if step.quote is not None else step.text, step.text)
        elif isinstance(step, Code):
            events.append(
                {"kind": "code_snapshot", "language": language, "code": step.code, "at_ms": at_ms}
            )
            last_code = (len(events), step.code)
            for signal_id, quote in step.shows:
                tag(signal_id, quote, step.code)
        else:
            if last_code is None:
                raise StoryError(f"{story.name}: a test run before any code")
            tests = files.visible_tests if step.suite == "visible" else files.hidden_tests
            if tests is None:
                raise StoryError(f"{story.name}: the problem has no {step.suite} tests")
            result = RUNNER.run_suite(last_code[1], tests, language, files.data_sql or "")
            if result["error"] is not None:
                raise StoryError(f"{story.name}: the code does not load: {result['error']}")
            events.append(
                {
                    "kind": "test_run",
                    "suite": step.suite,
                    "code_seq": last_code[0],
                    "passed": result["passed"],
                    "failed": result["failed"],
                    "failures": result["failures"],
                    "provenance": "browser",
                    "at_ms": at_ms,
                }
            )
            if step.suite == "visible":
                visible_runs.append(len(events))
        at_ms += _duration_ms(step)

    if last_code is not None:
        for signal_id, finding in tagged.items():
            seq = finding["evidence"][0]["seq"]  # type: ignore[index]
            if events[seq - 1]["kind"] == "code_snapshot" and seq != last_code[0]:
                raise StoryError(
                    f"{story.name}: {signal_id} quotes code that is not the final code"
                )

    known = {s.id for s in rubric.signals}
    for signal_id in set(tagged) | set(story.absent):
        if signal_id not in known:
            raise StoryError(f"{story.name}: {signal_id} is not a signal of {rubric.id}")
    signals: dict[str, object] = {}
    for signal in rubric.signals:
        if signal.computed == "visible_tests_run":
            if signal.id in tagged or signal.id in story.absent:
                raise StoryError(f"{story.name}: {signal.id} is answered by code")
            if visible_runs:
                signals[signal.id] = {
                    "answer": "present",
                    "evidence": [
                        {
                            "seq": visible_runs[0],
                            "quote": f"The visible tests were run {len(visible_runs)} time(s).",
                        }
                    ],
                    "computed": True,
                }
            else:
                signals[signal.id] = {
                    "answer": "absent",
                    "reason": "No run of the visible tests was recorded.",
                }
        elif signal.id in tagged:
            if signal.id in story.absent:
                raise StoryError(f"{story.name}: {signal.id} is both shown and absent")
            signals[signal.id] = tagged[signal.id]
        elif signal.stage is not None and signal.stage not in reached:
            if signal.id in story.absent:
                raise StoryError(f"{story.name}: {signal.id} is in a stage never reached")
            signals[signal.id] = {"answer": "not_assessed"}
        elif signal.id == HINT_SIGNAL and hint_count == 0:
            if signal.id in story.absent:
                raise StoryError(f"{story.name}: {signal.id} cannot be absent with no hint")
            signals[signal.id] = {"answer": "not_assessed"}
        elif signal.id in story.absent:
            signals[signal.id] = {"answer": "absent", "reason": story.absent[signal.id]}
        else:
            raise StoryError(f"{story.name}: no label for {signal.id}")
    for signal_id in story.deletable:
        if signal_id not in tagged:
            raise StoryError(f"{story.name}: deletable {signal_id} is not shown")

    session: dict[str, object] = {
        "meta": {
            "problem_id": problem.id,
            "interview_type": problem.interview_type,
            "started_at": story.started_at,
            "job_level": story.job_level,
        },
        "events": events,
    }
    labels: dict[str, object] = {"signals": signals, "unscored_strengths": []}
    return session, labels


def _dump(value: object) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


def write_all(out: Path) -> None:
    (out / "sessions").mkdir(parents=True, exist_ok=True)
    (out / "labels").mkdir(parents=True, exist_ok=True)
    deletable: dict[str, list[str]] = {}
    for story in STORIES:
        session, labels = build(story)
        (out / "sessions" / f"{story.name}.json").write_text(_dump(session), encoding="utf-8")
        (out / "labels" / f"{story.name}.json").write_text(_dump(labels), encoding="utf-8")
        deletable[story.name] = list(story.deletable)
    (out / "deletable.json").write_text(_dump(deletable), encoding="utf-8")


# -- Let each client through at most so many times a window (coding) ----------------------------

CODING_STRONG_CODE = '''from collections import deque


def admit(requests: list[tuple[str, int]], limit: int, window: int) -> list[bool]:
    """Whether each request is let through, in order."""
    # One queue of let-through times per client. The input list is only read.
    recent_by_client: dict[str, deque[int]] = {}
    decisions: list[bool] = []
    for client, time in requests:
        recent = recent_by_client.setdefault(client, deque())
        while recent and recent[0] <= time - window:
            recent.popleft()
        allowed = len(recent) < limit
        if allowed:
            recent.append(time)
        decisions.append(allowed)
    return decisions
'''

CODING_MID_FIRST = """def admit(requests, limit, window):
    times = {}
    result = []
    for client, t in requests:
        times.setdefault(client, [])
        result.append(len(times[client]) < limit)
        times[client].append(t)
    return result
"""

CODING_MID_CODE = """from collections import deque


def admit(requests, limit, window):
    times = {}
    result = []
    for client, t in requests:
        q = times.setdefault(client, deque())
        while q and q[0] <= t - window:
            q.popleft()
        result.append(len(q) < limit)
        q.append(t)
    return result
"""

CODING_WEAK_FIRST = """def admit(requests, limit, window):
    return [True for r in requests]
"""

CODING_WEAK_CODE = """def admit(requests, limit, window):
    requests.sort()
    out = []
    count = 0
    for c, t in requests:
        if count < limit:
            out.append(True)
        else:
            out.append(False)
        count += 1
    return out
"""

SERVERS_ANSWER = "Then the counts must be shared, for example in Redis with a sorted set per client, or each server gets a share of the limit and we accept some slack."


def _coding_strong(job_level: str) -> Story:
    senior = job_level == "senior"
    shows = [
        ("cq_no_input_change", "The input list is only read."),
        ("cq_structure", "recent_by_client: dict[str, deque[int]] = {}"),
        ("cq_names", "decisions: list[bool] = []"),
        ("co_per_client", "recent_by_client.setdefault(client, deque())"),
        ("co_boundary", "recent[0] <= time - window"),
        ("co_sliding", "recent.popleft()"),
    ]
    if senior:
        shows.append(("co_zero_limit", "allowed = len(recent) < limit"))
    shows.append(("co_rejected_free", "recent.append(time)"))
    idle = (
        (
            C(
                "In a real gateway I'd delete a client's queue once it's empty, or memory grows with every client ever seen.",
                "cx_idle_clients",
                "delete a client's queue once it's empty",
            ),
        )
        if senior
        else ()
    )
    return Story(
        problem="se-rate-limit",
        job_level=job_level,
        tier="strong",
        started_at="2026-12-24T09:00:00Z" if senior else "2026-12-24T08:00:00Z",
        steps=(
            S("clarify"),
            C(
                "Before I code: a rejected request doesn't count toward the limit, right? Only the ones I let through.",
                "ps_clarifies_rules",
                "a rejected request doesn't count toward the limit",
            ),
            I("Right, only let-through requests count."),
            C(
                "Edge cases I'll keep in mind: several requests at the same second, a request exactly one window after another, and a limit of zero.",
                "ps_names_edge_cases",
                "several requests at the same second, a request exactly one window after another",
            ),
            S("approach"),
            C(
                "For each client I'll keep a queue of the times I let through. On each request I drop times that have left the window, then compare the queue's length with the limit.",
                "ps_states_approach",
                "For each client I'll keep a queue of the times I let through",
            ),
            C(
                "Fixed buckets would be simpler, but they let a burst through across a bucket edge, so I'll use a sliding window.",
                "ps_compares_options",
                "they let a burst through across a bucket edge, so I'll use a sliding window",
            ),
            I("Go ahead."),
            S("code"),
            C(
                "Writing the loop now: pop old times from the front, then decide, and only append when I let it through.",
                "cm_explains",
                "pop old times from the front, then decide",
            ),
            Code(CODING_STRONG_CODE, tuple(shows)),
            Run("visible"),
            C("All three visible tests pass."),
            S("test"),
            C(
                "My own case: requests at seconds 0, 5 and 10 with a limit of one, where 5 is rejected and 10 should pass, because the rejected one doesn't count.",
                "te_own_case",
                "where 5 is rejected and 10 should pass",
            ),
            C(
                "And the edge: with a window of 10, a request at 0 and one at 10 both pass, but one at 9 is rejected. It does that.",
                "te_boundary",
                "a request at 0 and one at 10 both pass, but one at 9 is rejected",
            ),
            S("wrap_up"),
            Run("hidden"),
            I("What does it cost?"),
            C(
                "Time is linear in the number of requests.",
                "cx_states_time",
                "Time is linear in the number of requests",
            ),
            C(
                "Each time is appended once and popped at most once, so the work per request is constant on average.",
                "cx_amortised",
                "appended once and popped at most once",
            ),
            C(
                "Extra memory is at most limit times per client, so it's bounded by clients times the limit.",
                "cx_states_space",
                "at most limit times per client",
            ),
            *idle,
            I("And if the gateway ran on several servers?"),
            C(
                SERVERS_ANSWER,
                "ps_several_servers",
                "the counts must be shared, for example in Redis",
            )
            if senior
            else C(SERVERS_ANSWER),
            I("Can you sum up?"),
            C(
                "It lets each client through up to the limit in any rolling window, counting only what it let through. Its limit is that it holds everything in one process's memory.",
                "cm_summarises",
                "counting only what it let through",
            ),
            I("Thank you, that's time."),
        ),
        absent={},
        deletable=("te_boundary", "ps_compares_options"),
    )


def _coding_mid(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "ps_clarifies_rules": "The candidate asked nothing about whether rejected requests count.",
        "ps_compares_options": "The candidate asked which window to use and never weighed one against the other.",
        "co_rejected_free": "The final code appends every request's time, rejected ones too.",
        "cq_names": "The final code names its queue q and its time t.",
        "te_boundary": "The candidate's own test was three requests at different seconds, not the window's edge or one second.",
        "cx_amortised": "The candidate gave the total cost but not the cost per request.",
        "cm_summarises": "The candidate said what the function returns but named no limit.",
    }
    if senior:
        absent["ps_several_servers"] = (
            "Asked about several servers, the candidate said they had not thought about it."
        )
        absent["cx_idle_clients"] = (
            "The candidate never said how memory stays bounded when clients stop sending."
        )
    shows = [
        ("cq_structure", "times = {}"),
        ("co_per_client", "times.setdefault(client, deque())"),
        ("co_boundary", "q[0] <= t - window"),
        ("co_sliding", "q.popleft()"),
    ]
    if senior:
        shows.append(("co_zero_limit", "result.append(len(q) < limit)"))
    return Story(
        problem="se-rate-limit",
        job_level=job_level,
        tier="mid",
        started_at="2026-12-24T11:00:00Z" if senior else "2026-12-24T10:00:00Z",
        steps=(
            S("clarify"),
            C("Each client gets its own limit, I assume."),
            I("Yes."),
            C(
                "I'll watch for requests at the same second and an empty list.",
                "ps_names_edge_cases",
                "requests at the same second and an empty list",
            ),
            S("approach"),
            C(
                "I'll keep the recent times for each client in a list and count how many are inside the window.",
                "ps_states_approach",
                "keep the recent times for each client in a list",
            ),
            C("Should I count by fixed minutes or by a rolling window? I'm stuck on that."),
            H(1),
            C(
                "So only the requests from the last window seconds matter. I'll drop older ones from the front of a queue.",
                "cm_uses_hint_well",
                "only the requests from the last window seconds matter",
            ),
            S("code"),
            Code(CODING_MID_FIRST),
            C(
                "Now the dictionary of queues and the loop.",
                "cm_explains",
                "Now the dictionary of queues and the loop",
            ),
            Code(CODING_MID_CODE, tuple(shows)),
            C(
                "I only read the input list, I never change it.",
                "cq_no_input_change",
                "I only read the input list",
            ),
            Run("visible"),
            S("test"),
            C(
                "I'll try client a three times in a row with a limit of two: the third is rejected.",
                "te_own_case",
                "client a three times in a row with a limit of two",
            ),
            S("wrap_up"),
            Run("hidden"),
            I("What does it cost?"),
            C("It's linear in requests.", "cx_states_time", "It's linear in requests"),
            C(
                "Memory grows with the number of clients and the limit.",
                "cx_states_space",
                "Memory grows with the number of clients and the limit",
            ),
            I("And if the gateway ran on several servers?"),
            C("I haven't thought about that."),
            I("Can you sum up?"),
            C("It gives a yes or no for each request."),
            I("Thank you, that's time."),
        ),
        absent=absent,
        deletable=("ps_names_edge_cases",),
    )


def _coding_weak(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "ps_clarifies_rules": "The candidate asked nothing about rejected requests or clients.",
        "ps_states_approach": "Asked for an approach, the candidate said they would just start.",
        "ps_names_edge_cases": "The candidate named no edge case.",
        "ps_compares_options": "The candidate never weighed two approaches.",
        "co_sliding": "The final code has no window at all.",
        "co_boundary": "The final code never looks at the time.",
        "co_rejected_free": "The final code counts every request, rejected ones too.",
        "co_per_client": "The final code keeps one count for all clients.",
        "cq_names": "The final code names its variables out, c and t.",
        "cq_structure": "The final code keeps one counter, not a collection per client.",
        "cq_no_input_change": "The final code sorts the caller's list in place.",
        "te_own_case": "The candidate wrote and described no test case.",
        "te_boundary": "The candidate tested no edge case.",
        "cm_explains": "The candidate wrote both versions without saying what they were doing.",
        "cm_uses_hint_well": "After three hints the candidate never said how any of them changed the code.",
    }
    return Story(
        problem="se-rate-limit",
        job_level=job_level,
        tier="weak",
        started_at="2026-12-24T13:00:00Z" if senior else "2026-12-24T12:00:00Z",
        steps=(
            S("clarify"),
            C("Seems simple. I'll start."),
            I("Anything about the rules you'd like to check?"),
            C("No."),
            S("approach"),
            I("What approach will you take?"),
            C("I'll just start and see."),
            S("code"),
            Code(CODING_WEAK_FIRST),
            I("What happens when a client goes over the limit?"),
            C("I'm not sure."),
            H(1),
            C("Hmm."),
            H(2),
            C("OK, I'll add a counter."),
            Code(CODING_WEAK_CODE, (("co_zero_limit", "if count < limit:"),) if senior else ()),
            H(3),
            C("I don't really see how the time fits in."),
            S("test"),
            I("Can you test a case of your own?"),
            C("I don't have time."),
            I("We're out of time. Thank you."),
            Run("hidden"),
        ),
        absent=absent,
    )


# -- Seat holds for a concert ticket sale (design) ----------------------------------------------


def _design_strong(job_level: str) -> Story:
    senior = job_level == "senior"
    hot = (
        (
            C(
                "For one huge show I'd keep its seats in their own partition and send its holds through a single writer per section, so a few hot rows don't become the bottleneck.",
                "ar_hot_show",
                "send its holds through a single writer per section",
            ),
        )
        if senior
        else ()
    )
    late = (
        (
            C(
                "If a payment succeeds after the hold expired and someone else has the seat, we refund at once and tell the buyer. If the seat is still free, we confirm it.",
                "de_paid_after_expiry",
                "we refund at once and tell the buyer",
            ),
        )
        if senior
        else ()
    )
    return Story(
        problem="se-seat-holds",
        job_level=job_level,
        tier="strong",
        started_at="2026-12-23T15:00:00Z" if senior else "2026-12-23T14:00:00Z",
        steps=(
            S("requirements"),
            C(
                "I'll go through requirements, numbers, the API and data, the architecture, one deep dive, then trade-offs.",
                "cm_structure",
                "requirements, numbers, the API and data, the architecture",
            ),
            C(
                "How many seats does a big show have, and how many people turn up when sales open?",
                "rq_asks_scale",
                "How many seats does a big show have",
            ),
            I("A big show has 20,000 seats, and about 300,000 people are waiting when sales open."),
            C("How long does a hold last?"),
            I("A hold lasts 8 minutes. Seats not paid for by then go back on sale."),
            C(
                "The must-have is that no seat is ever sold twice, and that holds expire. Seating friends together or a map that updates instantly are nice-to-haves.",
                "rq_must_vs_nice",
                "The must-have is that no seat is ever sold twice",
            ),
            C(
                "I'll assume one show at a time is the hot one, and that payment is a separate provider we call.",
                "rq_states_assumptions",
                "I'll assume one show at a time is the hot one",
            ),
            S("estimation"),
            C("How often does each person load the seat map?"),
            I("Each person loads the seat map about 10 times in the first 10 minutes."),
            I("Half of all seat map loads in those 10 minutes come in the first minute."),
            C(
                "300,000 people times 10 loads is 3 million loads in 10 minutes, so about 5,000 a second on average.",
                "es_load",
                "about 5,000 a second on average",
            ),
            C(
                "Half of that in the first minute is 1.5 million in 60 seconds, so about 25,000 a second at the peak.",
                "es_peak",
                "about 25,000 a second at the peak",
            ),
            C("How many seats are in an order, and how fast does it sell out?"),
            I("A typical order is 2.5 seats, and a big show sells out in about 10 minutes."),
            C(
                "20,000 seats over 2.5 per order is 8,000 orders in 10 minutes, about 13 a second, which one database can take.",
                "es_orders",
                "about 13 a second, which one database can take",
            ),
            S("interfaces"),
            C(
                "Three calls: get the seat map for a show, hold a list of seats, and pay for a hold.",
                "id_api",
                "get the seat map for a show, hold a list of seats, and pay for a hold",
            ),
            C(
                "A seat row has the show, the seat, its state, the holder and the hold's expiry time.",
                "id_hold_record",
                "the holder and the hold's expiry time",
            ),
            C("Can the payment provider call back more than once?"),
            I("The payment provider sometimes calls back twice for the same payment."),
            C(
                "Then we store the payment id with the order, so a second callback for the same payment does nothing.",
                "id_idempotency",
                "a second callback for the same payment does nothing",
            ),
            S("architecture"),
            C(
                "Components: a seat map service behind a cache, a hold service that writes to the database, a payment service that talks to the provider, and a job that tidies expired holds.",
                "ar_components",
                "a seat map service behind a cache, a hold service",
            ),
            C(
                "The seat map comes from the cache, refreshed every second or two, so the 25,000 reads a second never touch the database that takes holds.",
                "ar_read_path",
                "never touch the database that takes holds",
            ),
            I("What happens when two buyers click the same seat at once?"),
            C(
                "The hold is one update: set the holder where the seat is free or its hold has expired. Only one update matches, and the second buyer gets zero rows and an error.",
                "ar_no_double_sale",
                "Only one update matches, and the second buyer gets zero rows",
            ),
            *hot,
            S("deep_dive"),
            I("Pick one part to go deeper on."),
            C(
                "Holds. The update checks state and expiry in its where clause, inside one transaction for every seat in the order, so an order holds all its seats or none.",
                "de_one_deep_dive",
                "an order holds all its seats or none",
            ),
            C(
                "Expired holds don't need a job to be correct, because the hold update treats an expired hold as free. A job every minute just tidies them and refreshes the cache.",
                "de_hold_expiry",
                "treats an expired hold as free",
            ),
            *late,
            S("tradeoffs"),
            I("What did you give up, and what breaks?"),
            C(
                "I chose a conditional update over a distributed lock, because the database already gives me the guarantee and a lock is one more thing to fail.",
                "tf_alternative",
                "a conditional update over a distributed lock",
            ),
            C(
                "Two things break: the payment provider times out, so a hold expires mid-payment, and the cache shows a seat as free that's already held, so the hold fails and we ask the buyer to pick again.",
                "tf_failure_modes",
                "the payment provider times out",
            ),
            C(
                "For the first minute I'd add a waiting room that lets people in at a steady rate, so the rush doesn't hit everything at once.",
                "tf_waiting_room",
                "add a waiting room that lets people in at a steady rate",
            ),
            I("Is it a problem that the cache can be out of date?"),
            C(
                "No, the map can be a second out of date, because the hold itself is checked in the database.",
                "cm_responds_to_probes",
                "the map can be a second out of date",
            ),
            C(
                "To sum up: the cache serves reads, a conditional update makes double sales impossible and payments are idempotent. The price is a map that can be a second stale and a waiting room on big nights.",
                "cm_summarises",
                "a conditional update makes double sales impossible",
            ),
            I("Thank you, that's time."),
        ),
        absent={},
        deletable=("tf_waiting_room", "de_hold_expiry"),
    )


def _design_mid(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "rq_must_vs_nice": "The candidate never separated must-have needs from nice-to-have ones.",
        "es_peak": "The candidate worked out the average load but not the rush in the first minute.",
        "es_orders": "The candidate never worked out orders per second.",
        "id_idempotency": "The candidate never said what happens when the payment provider calls back twice.",
        "ar_read_path": "The seat map reads go to the same database that takes holds.",
        "de_hold_expiry": "The candidate never said how expired holds go back on sale.",
        "tf_waiting_room": "Asked about the first minute's rush, the candidate suggested more web servers, not a waiting room or queue.",
        "cm_summarises": "The candidate did not sum up the trade-offs.",
    }
    if senior:
        absent["ar_hot_show"] = (
            "The candidate never said how one very popular show is kept from overloading the database."
        )
        absent["de_paid_after_expiry"] = (
            "The candidate never said what happens when a payment succeeds after its hold expired."
        )
    return Story(
        problem="se-seat-holds",
        job_level=job_level,
        tier="mid",
        started_at="2026-12-23T17:00:00Z" if senior else "2026-12-23T16:00:00Z",
        steps=(
            S("requirements"),
            C(
                "I'll do requirements, a quick estimate, then the design.",
                "cm_structure",
                "I'll do requirements, a quick estimate, then the design",
            ),
            C(
                "How many people come when sales open?",
                "rq_asks_scale",
                "How many people come when sales open?",
            ),
            I("A big show has 20,000 seats, and about 300,000 people are waiting when sales open."),
            C(
                "I'll assume payment is an outside provider.",
                "rq_states_assumptions",
                "I'll assume payment is an outside provider",
            ),
            S("estimation"),
            C("How often do people load the map?"),
            I("Each person loads the seat map about 10 times in the first 10 minutes."),
            C(
                "So 3 million loads over 10 minutes, about 5,000 a second.",
                "es_load",
                "3 million loads over 10 minutes, about 5,000 a second",
            ),
            S("interfaces"),
            C(
                "The API is get seat map, hold seats and checkout.",
                "id_api",
                "get seat map, hold seats and checkout",
            ),
            C(
                "Each seat has a status, the user holding it and an expiry time.",
                "id_hold_record",
                "the user holding it and an expiry time",
            ),
            S("architecture"),
            C(
                "There's a web tier for the pages, a seat service that takes holds, and the database that stores seats.",
                "ar_components",
                "a seat service that takes holds",
            ),
            I("What happens when two buyers click the same seat at once?"),
            C("The seat service checks whether it's free first, and then writes the hold."),
            I("What if both check at the same moment?"),
            H(1),
            C(
                "Then the write itself has to check: update the seat only where it's still free, and whoever's update changes no row has lost.",
                "ar_no_double_sale",
                "update the seat only where it's still free",
            ),
            S("deep_dive"),
            C(
                "I'll go into checkout: it starts a payment, and when the provider confirms, the seat goes from held to sold in one transaction.",
                "de_one_deep_dive",
                "the seat goes from held to sold in one transaction",
            ),
            S("tradeoffs"),
            C(
                "I picked the database over Redis for holds, because I'd rather have one source of truth than faster writes.",
                "tf_alternative",
                "the database over Redis for holds",
            ),
            C(
                "If the database goes down, nobody can buy, and if payment is slow, holds might expire.",
                "tf_failure_modes",
                "If the database goes down, nobody can buy",
            ),
            I("Anything you'd add for the rush in the first minute?"),
            C("I'd add more web servers.", "cm_responds_to_probes", "I'd add more web servers"),
            I("Thank you, that's time."),
        ),
        absent=absent,
        deletable=("tf_alternative",),
    )


def _design_weak(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "rq_asks_scale": "Asked whether they wanted to know the scale, the candidate said no.",
        "rq_states_assumptions": "The candidate stated no assumption.",
        "rq_must_vs_nice": "The candidate never separated must-have needs from nice-to-have ones.",
        "es_load": "Asked for an estimate, the candidate said only that it is a lot of traffic.",
        "es_peak": "The candidate never looked at the rush when sales open.",
        "es_orders": "The candidate never worked out orders per second.",
        "id_hold_record": "The candidate never said what a hold records.",
        "id_api": "The candidate named one buy endpoint, not the calls for the map, holds and payment.",
        "id_idempotency": "The candidate never said what happens when the payment provider calls back twice.",
        "ar_components": "The candidate named a buy service and the database, not the parts for the seat map, holds or payment.",
        "ar_no_double_sale": "After two hints the candidate said to check the seat and then write it, which two buyers can both pass.",
        "ar_read_path": "The candidate never separated reading the seat map from taking holds.",
        "de_one_deep_dive": "Asked to go deeper, the candidate named a language and framework, not a mechanism.",
        "de_hold_expiry": "The candidate never said how expired holds go back on sale.",
        "cm_structure": "The candidate started with microservices and never set out how they would work through the design.",
        "cm_responds_to_probes": "Asked what stops a double sale, the candidate said the database would handle it, without saying how.",
    }
    if senior:
        absent["ar_hot_show"] = (
            "The candidate never said how one very popular show is kept from overloading the database."
        )
        absent["de_paid_after_expiry"] = (
            "The candidate never said what happens when a payment succeeds after its hold expired."
        )
    return Story(
        problem="se-seat-holds",
        job_level=job_level,
        tier="weak",
        started_at="2026-12-23T19:00:00Z" if senior else "2026-12-23T18:00:00Z",
        steps=(
            S("requirements"),
            C("So we need a website where people buy tickets. I'll use microservices."),
            I("Is there anything you'd like to know about the scale?"),
            C("No, microservices will scale."),
            S("estimation"),
            I("Can you estimate the load?"),
            C("It's a lot of traffic, so we need a big cluster."),
            S("interfaces"),
            I("What would the API look like?"),
            C("A buy endpoint."),
            S("architecture"),
            C("Users call the buy service, which writes the order to the database."),
            I("What stops two people buying the same seat?"),
            C("The database will handle it."),
            H(1),
            C("I'm not sure what you mean."),
            H(2),
            C("Maybe we check the seat is free first, then write the order."),
            S("deep_dive"),
            I("Pick one part to go deeper on."),
            C("The buy service would be in Java with Spring."),
            I("We're out of time. Thank you."),
        ),
        absent=absent,
    )


STORIES = tuple(
    make(job_level)
    for make in (
        _coding_weak,
        _coding_mid,
        _coding_strong,
        _design_weak,
        _design_mid,
        _design_strong,
    )
    for job_level in ("mid", "senior")
)


if __name__ == "__main__":
    write_all(OUT)
