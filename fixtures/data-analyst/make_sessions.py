# ruff: noqa: E501  (the stories are sentences a candidate says, kept whole on one line)
"""Write the data analyst planted sessions and their labels (docs/planted-sessions.md).

Run from the repository root: `uv run python fixtures/data-analyst/make_sessions.py`. The output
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


# -- Monthly net revenue for each store (SQL) ---------------------------------------------------

SQL_STRONG_CODE = """with refunded as (
    select order_id, sum(amount) as refunded
    from refunds
    group by order_id
),
monthly as (
    select
        o.store,
        date_trunc('month', o.ordered_on)::date as month,
        round(sum(o.amount - coalesce(r.refunded, 0)), 2) as net_revenue
    from orders o
    left join refunded r on r.order_id = o.order_id
    group by o.store, month
)
select
    store,
    month,
    net_revenue,
    case
        when lag(month) over by_store = (month - interval 1 month)::date
        then net_revenue - lag(net_revenue) over by_store
    end as change
from monthly
window by_store as (partition by store order by month)
order by store, month;
"""

SQL_MID_FIRST = """select
    o.store,
    date_trunc('month', o.ordered_on)::date as month,
    sum(o.amount) - sum(coalesce(r.amount, 0)) as net_revenue
from orders o
left join refunds r on r.order_id = o.order_id
group by o.store, month
order by o.store, month;
"""

SQL_MID_CODE = """with refunded as (
    select order_id, sum(amount) as refunded
    from refunds
    group by order_id
),
monthly as (
    select
        o.store,
        date_trunc('month', o.ordered_on)::date as month,
        round(sum(o.amount - coalesce(r.refunded, 0)), 2) as net_revenue
    from orders o
    left join refunded r on r.order_id = o.order_id
    group by o.store, date_trunc('month', o.ordered_on)
)
select
    store,
    month,
    net_revenue,
    net_revenue - lag(net_revenue) over (partition by store order by month) as change
from monthly
order by store, month;
"""

SQL_WEAK_FIRST = """select store, ordered_on, sum(amount)
from orders
group by store, ordered_on;
"""

SQL_WEAK_CODE = """select o.store, o.ordered_on, sum(o.amount - r.amount), 0
from orders o join refunds r on r.order_id = o.order_id
group by o.store, o.ordered_on
order by o.store, o.ordered_on;
"""


def _sql_strong(job_level: str) -> Story:
    senior = job_level == "senior"
    extra = (
        (
            C(
                "As a last check, all orders add up to 445 and all refunds to 115, so the months should total 330, and they do.",
                "ch_totals",
                "all orders add up to 445 and all refunds to 115",
            ),
            C(
                "One caveat for the dashboard: refunds can still arrive for recent orders, so the last month or two will drop a little later.",
                "co_late_refunds",
                "refunds can still arrive for recent orders",
            ),
        )
        if senior
        else ()
    )
    return Story(
        problem="da-store-revenue",
        job_level=job_level,
        tier="strong",
        started_at="2026-12-24T09:00:00Z" if senior else "2026-12-24T08:00:00Z",
        steps=(
            S("clarify"),
            C(
                "Before I start: a refund paid in February for a January order still comes off January, right?",
                "ps_clarifies_refunds",
                "a refund paid in February for a January order still comes off January",
            ),
            I("Yes. A refund counts in the month of its order."),
            C("And a store with no orders in a month simply has no row for that month?"),
            I("Yes."),
            S("plan"),
            C(
                "First I total each order's refunds, then join that to orders and group by store and month, then use lag over each store's months for the change.",
                "ps_states_plan",
                "First I total each order's refunds, then join that to orders",
            ),
            C(
                "I could join the monthly table to itself on the month before, but a window with lag reads better and scans the months once, so I'll use lag and check the earlier month really is the one before.",
                "ps_compares_options",
                "a window with lag reads better and scans the months once",
            ),
            I("Go ahead."),
            S("query"),
            C(
                "I'm writing the refunds CTE first, one row per order, so the join can't repeat an order.",
                "cm_explains",
                "I'm writing the refunds CTE first, one row per order",
            ),
            Code(
                SQL_STRONG_CODE,
                (
                    ("qq_steps", "with refunded as ("),
                    ("co_order_once", "select order_id, sum(amount) as refunded"),
                    ("qq_names", "monthly as ("),
                    ("co_refund_month", "date_trunc('month', o.ordered_on)::date as month"),
                    ("co_keeps_unrefunded", "o.amount - coalesce(r.refunded, 0)"),
                    (
                        "co_gap_month",
                        "when lag(month) over by_store = (month - interval 1 month)::date",
                    ),
                    ("co_change_sign", "then net_revenue - lag(net_revenue) over by_store"),
                    ("qq_no_repeat", "window by_store as (partition by store order by month)"),
                ),
            ),
            Run("visible"),
            C("All three visible tests pass."),
            S("check"),
            I("How do you know the numbers are right?"),
            C(
                "North in March: orders 4 and 5 are 30 and 90, and order 5 had refunds of 10 and 15, so 120 minus 25 is 95, which is what the query shows.",
                "ch_by_hand",
                "so 120 minus 25 is 95, which is what the query shows",
            ),
            C(
                "An edge case: south has no February orders, so March's change is empty rather than minus 80, and order 7's full refund leaves March at zero.",
                "ch_edge_case",
                "south has no February orders, so March's change is empty",
            ),
            *extra,
            S("wrap_up"),
            Run("hidden"),
            I("How would you show these numbers to store managers?"),
            C(
                "A line for each store with the monthly net revenue, the change as a bar under it, and a note that the current month is still open."
            ),
            I("Can you sum up?"),
            C(
                "It gives each store's monthly takings after refunds and the change from the month before. Its limit is that it shows the size of a change, not its reason.",
                "cm_summarises",
                "each store's monthly takings after refunds and the change",
            ),
            I("Thank you, that's time."),
        ),
        absent={},
        deletable=("ch_edge_case", "ps_compares_options"),
    )


def _sql_mid(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "ps_compares_options": "The candidate never weighed two ways to find the month before.",
        "co_gap_month": "The final query takes the change from the store's last month with orders, so south's March shows minus 80 though south had no February orders.",
        "qq_no_repeat": "The final query writes date_trunc('month', o.ordered_on) twice, in the select and in the group by.",
        "ch_edge_case": "The candidate checked one month by hand but no edge case such as a month with no orders before it.",
        "cm_summarises": "The candidate said what the query returns but named no limit.",
    }
    if senior:
        absent["co_late_refunds"] = (
            "The candidate never said that refunds still to come will lower recent months."
        )
        absent["ch_totals"] = (
            "The candidate never checked the total over all months against all orders and refunds."
        )
    return Story(
        problem="da-store-revenue",
        job_level=job_level,
        tier="mid",
        started_at="2026-12-24T11:00:00Z" if senior else "2026-12-24T10:00:00Z",
        steps=(
            S("clarify"),
            C(
                "Which month does a refund count in, the order's or the refund's?",
                "ps_clarifies_refunds",
                "Which month does a refund count in",
            ),
            I("The month of its order."),
            S("plan"),
            C(
                "I'll join refunds to orders, group by store and month, and use lag for the change.",
                "ps_states_plan",
                "join refunds to orders, group by store and month, and use lag",
            ),
            S("query"),
            C(
                "Starting with the join and the monthly totals.",
                "cm_explains",
                "Starting with the join and the monthly totals",
            ),
            Code(SQL_MID_FIRST),
            Run("visible"),
            C(
                "Two visible tests fail because I don't have the change column yet, and north's March looks too high. Can I have a hint?"
            ),
            H(1),
            C(
                "Order 5 has two refunds, so the join doubles its 90. I'll total refunds per order first and then join.",
                "cm_uses_hint_well",
                "the join doubles its 90",
            ),
            Code(
                SQL_MID_CODE,
                (
                    ("qq_steps", "with refunded as ("),
                    ("co_order_once", "select order_id, sum(amount) as refunded"),
                    ("qq_names", "monthly as ("),
                    ("co_refund_month", "date_trunc('month', o.ordered_on)::date as month"),
                    ("co_keeps_unrefunded", "o.amount - coalesce(r.refunded, 0)"),
                    (
                        "co_change_sign",
                        "net_revenue - lag(net_revenue) over (partition by store order by month) as change",
                    ),
                ),
            ),
            Run("visible"),
            C("The three visible tests pass now."),
            S("check"),
            I("How do you know the numbers are right?"),
            C(
                "North in January is 100 minus the 20 refund on order 2, so 80, which matches.",
                "ch_by_hand",
                "North in January is 100 minus the 20 refund on order 2",
            ),
            S("wrap_up"),
            Run("hidden"),
            I("How would you show these numbers to store managers?"),
            C("A table for each store with the months down the side."),
            I("Can you sum up?"),
            C("It shows each store's net revenue by month and the change."),
            I("Thank you, that's time."),
        ),
        absent=absent,
        deletable=("ch_by_hand",),
    )


def _sql_weak(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "ps_clarifies_refunds": "The candidate asked nothing about which month a refund counts in.",
        "ps_states_plan": "Asked how the query would work, the candidate said they would see as they went.",
        "ps_compares_options": "The candidate never weighed two ways to find the month before.",
        "co_refund_month": "The final query groups by the order day, not by month.",
        "co_order_once": "The final query joins each refund row to its order, so an order refunded twice counts twice.",
        "co_keeps_unrefunded": "The final query uses an inner join to refunds, so orders with no refund are left out.",
        "co_gap_month": "The final query has no change from the month before at all.",
        "co_change_sign": "The final query's last column is always 0.",
        "qq_steps": "The final query is one select with no named steps.",
        "qq_names": "Two of the final query's four columns have no name of their own.",
        "qq_no_repeat": "The final query writes o.store and o.ordered_on twice each, in the group by and the order by.",
        "ch_by_hand": "The candidate checked no number against the tables.",
        "ch_edge_case": "The candidate checked no edge case.",
        "cm_explains": "The candidate wrote both queries without saying what they were doing.",
        "cm_uses_hint_well": "After three hints the candidate never said how any of them changed the query.",
    }
    if senior:
        absent["co_late_refunds"] = (
            "The candidate never said that refunds still to come will lower recent months."
        )
        absent["ch_totals"] = (
            "The candidate never checked the total over all months against all orders and refunds."
        )
    return Story(
        problem="da-store-revenue",
        job_level=job_level,
        tier="weak",
        started_at="2026-12-24T13:00:00Z" if senior else "2026-12-24T12:00:00Z",
        steps=(
            S("clarify"),
            C("Looks fine. I'll start."),
            I("Anything about refunds you would like to check first?"),
            C("No."),
            S("plan"),
            I("How will the query work?"),
            C("I'll see as I go."),
            S("query"),
            Code(SQL_WEAK_FIRST),
            I("Where do the refunds come in?"),
            C("I'll join them."),
            H(1),
            C("I don't follow."),
            H(2),
            C("OK."),
            Code(SQL_WEAK_CODE),
            H(3),
            C("I'll leave the change column for now."),
            S("check"),
            I("How do you know the numbers are right?"),
            C("It runs, so it should be fine."),
            I("We're out of time. Thank you."),
            Run("hidden"),
        ),
        absent=absent,
    )


# -- Why did the average order go up? (case) ----------------------------------------------------


def _case_strong(job_level: str) -> Story:
    senior = job_level == "senior"
    compare = (
        (
            C(
                "The two cities without the change are the control: their average barely moved, which points at the minimum and not at anything company-wide.",
                "ex_compare_cities",
                "The two cities without the change are the control",
            ),
        )
        if senior
        else ()
    )
    credit = (
        (
            C(
                "For the marketing lead: the campaign gets close to none of the rise. Its customers spend what they used to, so its value is in bringing them back, not in the average.",
                "re_campaign_credit",
                "the campaign gets close to none of the rise",
            ),
        )
        if senior
        else ()
    )
    return Story(
        problem="da-order-value",
        job_level=job_level,
        tier="strong",
        started_at="2026-12-23T15:00:00Z" if senior else "2026-12-23T14:00:00Z",
        steps=(
            S("clarify"),
            C(
                "I'll pin down the metric, check the data is sound, split the rise, explain it, and then say what to watch.",
                "cm_plan_first",
                "I'll pin down the metric, check the data is sound",
            ),
            C(
                "How is average order value counted: the food total, with or without discounts, delivery fees and tips?",
                "cl_definition",
                "How is average order value counted",
            ),
            I(
                "Average order value counts the food total after discounts, without delivery fees or tips."
            ),
            C(
                "And we're comparing this calendar month with last month?",
                "cl_period",
                "comparing this calendar month with last month",
            ),
            I("Yes. It rose from 21.40 dollars last month to 24.00 dollars this month."),
            S("check"),
            C(
                "Did anything change this month in how orders are recorded or counted?",
                "dq_recording",
                "Did anything change this month in how orders are recorded",
            ),
            I("Nothing changed this month in how orders are recorded or counted."),
            C(
                "What happened to the number of orders and to total revenue?",
                "dq_volume",
                "What happened to the number of orders",
            ),
            I("The number of orders fell 9% this month, and total revenue rose about 2%."),
            C(
                "So revenue barely moved while orders fell. The average went up mostly because the count went down."
            ),
            S("split"),
            C(
                "I'd split it by city and by order size, and by new against returning customers.",
                "bd_two_cuts",
                "split it by city and by order size",
            ),
            C(
                "How did the number of small orders, say under 25 dollars, change against large ones?",
                "bd_order_size",
                "How did the number of small orders",
            ),
            I(
                "On the 1st, the minimum order for free delivery went up from 15 to 25 dollars in two of the four cities."
            ),
            I(
                "In those two cities, orders under 25 dollars fell by about a third. In the other two cities the average order value barely moved."
            ),
            S("explain"),
            C(
                "So the higher free-delivery minimum is pushing people either to add to their order or not to order at all.",
                "ex_threshold",
                "the higher free-delivery minimum is pushing people",
            ),
            C(
                "The average rose because the small orders dropped out, not because people spend more per order.",
                "ex_mix_shift",
                "because the small orders dropped out",
            ),
            *compare,
            C("When did the campaign start?"),
            I(
                "The campaign, 10% off for customers who had not ordered in three months, started on the 15th."
            ),
            C(
                "The campaign started on the 15th, but the rise begins on the 1st, so the timing doesn't fit.",
                "ex_campaign",
                "the rise begins on the 1st, so the timing doesn't fit",
            ),
            S("recommend"),
            I("What should the team watch instead of, or as well as, the average?"),
            C(
                "Watch total revenue and orders per active customer next to the average, so a fall in orders can't look like a win.",
                "re_better_metric",
                "Watch total revenue and orders per active customer",
            ),
            C(
                "Next I'd compare small-order customers in the two cities before and after the 1st, to see how many stopped ordering.",
                "re_next_step",
                "compare small-order customers in the two cities before and after the 1st",
            ),
            *credit,
            S("wrap_up"),
            I("Please sum up."),
            C(
                "In short, the average rose because a higher free-delivery minimum in two cities cut small orders, not because of the campaign, and total revenue barely moved.",
                "cm_summary",
                "the average rose because a higher free-delivery minimum in two cities cut small orders",
            ),
            I("Thank you, that's time."),
        ),
        absent={},
        deletable=("ex_campaign", "dq_recording"),
    )


def _case_mid(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "cl_period": "The candidate never asked which periods are compared.",
        "dq_volume": "The candidate never looked at the number of orders.",
        "bd_order_size": "After the first hint the candidate chose to look at customer type, not at the mix of small and large orders.",
        "ex_mix_shift": "The candidate said the minimum explains the rise but not that it removed small orders rather than raised spending.",
        "re_next_step": "The candidate named no analysis to confirm the cause.",
    }
    if senior:
        absent["ex_compare_cities"] = (
            "The candidate never compared the cities with the higher minimum against the others."
        )
        absent["re_campaign_credit"] = (
            "The candidate never said how much of the rise the campaign should be credited with."
        )
    return Story(
        problem="da-order-value",
        job_level=job_level,
        tier="mid",
        started_at="2026-12-23T17:00:00Z" if senior else "2026-12-23T16:00:00Z",
        steps=(
            S("clarify"),
            C(
                "I'll check the metric, then the data, then dig into why.",
                "cm_plan_first",
                "check the metric, then the data, then dig into why",
            ),
            C(
                "Does the average include delivery fees?",
                "cl_definition",
                "Does the average include delivery fees?",
            ),
            I(
                "Average order value counts the food total after discounts, without delivery fees or tips."
            ),
            S("check"),
            C(
                "Was there any change in how orders are tracked?",
                "dq_recording",
                "any change in how orders are tracked",
            ),
            I("Nothing changed this month in how orders are recorded or counted."),
            S("split"),
            C(
                "Let me split by city and by customer type.",
                "bd_two_cuts",
                "split by city and by customer type",
            ),
            I(
                "On the 1st, the minimum order for free delivery went up from 15 to 25 dollars in two of the four cities."
            ),
            C("Customers in those cities might just be spending more."),
            H(1),
            C("Maybe, but I'd rather look at customer type first."),
            S("explain"),
            C(
                "The higher minimum in those cities probably explains it.",
                "ex_threshold",
                "The higher minimum in those cities probably explains it",
            ),
            C("When did the campaign start?"),
            I(
                "The campaign, 10% off for customers who had not ordered in three months, started on the 15th."
            ),
            C(
                "That's after the rise began, so I doubt the campaign is the cause.",
                "ex_campaign",
                "after the rise began, so I doubt the campaign is the cause",
            ),
            S("recommend"),
            I("What should the team watch instead of, or as well as, the average?"),
            C(
                "I'd add total revenue next to the average on the dashboard.",
                "re_better_metric",
                "add total revenue next to the average",
            ),
            S("wrap_up"),
            I("Please sum up."),
            C(
                "So it's the delivery minimum, not the campaign.",
                "cm_summary",
                "it's the delivery minimum, not the campaign",
            ),
            I("Thank you, that's time."),
        ),
        absent=absent,
        deletable=("ex_threshold",),
    )


def _case_weak(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "cl_definition": "Asked how the average is counted, the candidate said it did not matter.",
        "cl_period": "The candidate never asked which periods are compared.",
        "dq_recording": "The candidate took the dashboard as right and asked nothing about how orders are recorded.",
        "dq_volume": "The candidate never looked at the number of orders.",
        "bd_two_cuts": "The candidate looked only at the campaign's customers.",
        "bd_order_size": "After two hints the candidate guessed small orders might be down but never looked at the mix.",
        "ex_mix_shift": "The candidate said everyone is spending more.",
        "ex_threshold": "The candidate never connected the rise to the free-delivery minimum.",
        "ex_campaign": "The candidate credited the campaign without checking when it started.",
        "re_better_metric": "The candidate said to keep watching the average.",
        "re_next_step": "The candidate named no analysis to confirm the cause.",
        "cm_plan_first": "The candidate gave an answer before saying how they would work through the problem.",
    }
    if senior:
        absent["ex_compare_cities"] = (
            "The candidate never compared the cities with the higher minimum against the others."
        )
        absent["re_campaign_credit"] = (
            "The candidate gave the campaign all of the credit without weighing it."
        )
    return Story(
        problem="da-order-value",
        job_level=job_level,
        tier="weak",
        started_at="2026-12-23T19:00:00Z" if senior else "2026-12-23T18:00:00Z",
        steps=(
            S("clarify"),
            C("The campaign worked. That's clear from the dashboard."),
            I("How is the average counted?"),
            C("I don't think that matters here."),
            S("check"),
            I("Is the rise real?"),
            C("The dashboard says so, so yes."),
            S("split"),
            I("How would you break it down?"),
            C("I'd look at the campaign's customers."),
            H(1),
            C("Probably everyone is spending more."),
            H(2),
            C("OK, small orders might be down, but the campaign is still the main thing."),
            S("explain"),
            I("What caused the rise?"),
            C("The campaign, since it ran this month."),
            S("recommend"),
            I("What should the team watch?"),
            C("Keep watching the average. It's going up."),
            I("We're out of time. Thank you."),
        ),
        absent=absent,
    )


STORIES = tuple(
    make(job_level)
    for make in (_sql_weak, _sql_mid, _sql_strong, _case_weak, _case_mid, _case_strong)
    for job_level in ("mid", "senior")
)


if __name__ == "__main__":
    write_all(OUT)
