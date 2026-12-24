# ruff: noqa: E501  (the stories are sentences a candidate says, kept whole on one line)
"""Write the data scientist planted sessions and their labels (docs/planted-sessions.md).

Run from the repository root: `uv run python fixtures/data-scientist/make_sessions.py`. The output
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


# -- Who comes back in their second week (SQL) --------------------------------------------------

SQL_STRONG_CODE = """with second_week as (
    -- users who started a lesson from day 7 to day 13
    select distinct l.user_id
    from lessons as l
    join users as u on u.user_id = l.user_id
    where l.started_on between u.signed_up_on + 7 and u.signed_up_on + 13
)
select
    date_trunc('week', u.signed_up_on)::date as signup_week,
    count(*) as signed_up,
    count(s.user_id) as came_back,
    round(count(s.user_id) / count(*), 2) as return_rate
from users as u
left join second_week as s on s.user_id = u.user_id
group by signup_week
order by signup_week;
"""

SQL_MID_FIRST = """select
    date_trunc('week', u.signed_up_on)::date as signup_week,
    count(distinct u.user_id) as signed_up
from users u
join lessons l on l.user_id = u.user_id
group by signup_week
order by signup_week;
"""

SQL_MID_CODE = """select
    date_trunc('week', u.signed_up_on)::date as signup_week,
    count(distinct u.user_id) as signed_up,
    count(case when l.started_on between u.signed_up_on + 7 and u.signed_up_on + 13 then 1 end) as came_back,
    round(count(case when l.started_on between u.signed_up_on + 7 and u.signed_up_on + 13 then 1 end) / count(distinct u.user_id), 2) as return_rate
from users u
left join lessons l on l.user_id = u.user_id
group by signup_week
order by signup_week;
"""

SQL_WEAK_FIRST = """select u.signed_up_on, count(u.user_id), count(l.user_id)
from users u join lessons l on u.user_id = l.user_id
group by u.signed_up_on;
"""

SQL_WEAK_CODE = """select u.signed_up_on, count(u.user_id), count(l.user_id), count(l.user_id) / count(u.user_id)
from users u join lessons l on u.user_id = l.user_id
where l.started_on > u.signed_up_on + 7
group by u.signed_up_on
order by u.signed_up_on;
"""


def _sql_strong(job_level: str) -> Story:
    senior = job_level == "senior"
    recent = (
        (
            C(
                "One more thing for whoever reads this: anyone who signed up in the last 13 days hasn't had their whole second week yet, so the newest weeks will look too low until it ends. I'd mark those weeks as incomplete.",
                "co_recent_weeks",
                "hasn't had their whole second week yet",
            ),
        )
        if senior
        else ()
    )
    return Story(
        problem="ds-second-week",
        job_level=job_level,
        tier="strong",
        started_at="2026-12-24T09:00:00Z" if senior else "2026-12-24T08:00:00Z",
        steps=(
            S("clarify"),
            C(
                "Before I write anything: a user with no lessons still counts in signed_up and just doesn't count as came back, and a user with three lessons in their second week counts once. Is that right?",
                "ps_clarifies_edges",
                "a user with no lessons still counts in signed_up",
            ),
            I("Yes, both of those are right."),
            C(
                "And weeks start on Monday, so a Sunday signup belongs to the week that began six days before?"
            ),
            I("Yes, weeks start on Monday."),
            S("plan"),
            C(
                "My plan has two steps. First a CTE that finds every user with a lesson from day 7 to day 13. Then I start from users, left join that list, group by the Monday of the signup week, and count.",
                "ps_states_plan",
                "First a CTE that finds every user with a lesson from day 7 to day 13",
            ),
            C(
                "I could also use an exists subquery for each user, but the CTE reads more clearly and the database only scans lessons once, so I'll use the CTE.",
                "ps_compares_options",
                "the CTE reads more clearly and the database only scans lessons once",
            ),
            I("Sounds good. Go ahead."),
            S("query"),
            C(
                "I'm starting the CTE with distinct user ids from lessons joined to users, filtered on the day window.",
                "cm_explains",
                "I'm starting the CTE with distinct user ids",
            ),
            Code(
                SQL_STRONG_CODE,
                (
                    ("qq_steps", "with second_week as ("),
                    ("co_counts_users_once", "select distinct l.user_id"),
                    ("co_day_window", "between u.signed_up_on + 7 and u.signed_up_on + 13"),
                    ("co_monday_weeks", "date_trunc('week', u.signed_up_on)::date as signup_week"),
                    ("qq_names", "count(s.user_id) as came_back"),
                    ("co_rate_fraction", "round(count(s.user_id) / count(*), 2) as return_rate"),
                    (
                        "co_keeps_users_without_lessons",
                        "left join second_week as s on s.user_id = u.user_id",
                    ),
                ),
            ),
            C(
                "I put the day window in one place, inside the CTE, so the condition is written once and the outer query only counts.",
                "qq_no_repeat",
                "so the condition is written once",
            ),
            Run("visible"),
            C("The three visible tests pass."),
            S("check"),
            I("How do you know the numbers are right?"),
            C(
                "Let me check the first week by hand. Users 1 to 6 signed up between 2 and 8 March. User 1 came back on day 8, user 2 on days 8 and 10, user 5 on day 7. That's 3 of 6, so 0.5, which matches the first row.",
                "ch_by_hand",
                "That's 3 of 6, so 0.5, which matches the first row",
            ),
            C(
                "Now an edge case: user 3's only later lesson is on day 14, and user 6 has no lessons at all. Neither is in came_back, and both are in signed_up, which is what I want.",
                "ch_edge_case",
                "user 3's only later lesson is on day 14",
            ),
            *recent,
            S("wrap_up"),
            Run("hidden"),
            I("Lessons could have a billion rows. How would this behave?"),
            C(
                "The join from lessons to users in the CTE is the expensive part, because it touches every lesson ever started.",
                "sc_join_cost",
                "The join from lessons to users in the CTE is the expensive part",
            ),
            C(
                "I'd filter lessons to the date range the cohorts need before joining, and at that size I'd want the table partitioned by started_on so that filter skips most of the data.",
                "sc_remedy",
                "I'd filter lessons to the date range the cohorts need before joining",
            ),
            I("Can you sum up?"),
            C(
                "It returns one row per signup week with the users who signed up and the share who started a lesson on days 7 to 13. Its limit is that it says whether they came back, not how often.",
                "cm_summarises",
                "one row per signup week with the users who signed up",
            ),
            I("Thank you, that's time."),
        ),
        absent={},
        deletable=("ch_edge_case",),
    )


def _sql_mid(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "ps_compares_options": "The candidate wrote one query and never weighed another way to write it.",
        "co_counts_users_once": "The final query counts second-week lessons, not users, so user 2 with two such lessons counts twice.",
        "qq_steps": "The final query does all the work in one select with no named steps.",
        "qq_no_repeat": "The final query writes the day window condition twice, once for came_back and again inside return_rate.",
        "ch_edge_case": "The candidate checked one week's count but no edge case such as a user with no lessons or a lesson on day 14.",
        "sc_remedy": "The candidate suggested only a bigger warehouse, not a change to the query or the table.",
        "cm_summarises": "The candidate said what the query returns but named no limit.",
    }
    if senior:
        absent["co_recent_weeks"] = (
            "The candidate never said that the newest signup weeks have not had their whole second week."
        )
    return Story(
        problem="ds-second-week",
        job_level=job_level,
        tier="mid",
        started_at="2026-12-24T11:00:00Z" if senior else "2026-12-24T10:00:00Z",
        steps=(
            S("clarify"),
            C(
                "So I need one row per signup week. Do users with no lessons count in signed_up?",
                "ps_clarifies_edges",
                "Do users with no lessons count in signed_up?",
            ),
            I("Yes, every user who signed up counts in signed_up."),
            S("plan"),
            C(
                "I'll start from users, join lessons, and count per week with a case expression for the day window.",
                "ps_states_plan",
                "start from users, join lessons, and count per week",
            ),
            I("OK."),
            S("query"),
            C(
                "Writing the join now, and I'm using date_trunc to get the Monday of each week.",
                "cm_explains",
                "Writing the join now",
            ),
            Code(SQL_MID_FIRST),
            Run("visible"),
            C(
                "Two visible tests fail. I only have two columns so far, and the signed_up total is 9, not 11."
            ),
            H(1),
            C(
                "Right, the inner join drops anyone with no lessons, so I'll switch to a left join and count distinct users for signed_up.",
                "cm_uses_hint_well",
                "the inner join drops anyone with no lessons",
            ),
            Code(
                SQL_MID_CODE,
                (
                    ("co_monday_weeks", "date_trunc('week', u.signed_up_on)::date as signup_week"),
                    ("qq_names", "count(distinct u.user_id) as signed_up"),
                    ("co_day_window", "and u.signed_up_on + 13 then 1 end) as came_back"),
                    ("co_rate_fraction", "/ count(distinct u.user_id), 2) as return_rate"),
                    (
                        "co_keeps_users_without_lessons",
                        "left join lessons l on l.user_id = u.user_id",
                    ),
                ),
            ),
            Run("visible"),
            C("All three visible tests pass now."),
            S("check"),
            I("How do you know the numbers are right?"),
            C(
                "The second week has users 7, 8 and 9, and the query says 2 came back. User 7's lesson was on day 6, so that's right.",
                "ch_by_hand",
                "User 7's lesson was on day 6, so that's right",
            ),
            S("wrap_up"),
            Run("hidden"),
            I("Lessons could have a billion rows. How would this behave?"),
            C(
                "The left join from users to every lesson would be slow, since it makes a row for each lesson.",
                "sc_join_cost",
                "The left join from users to every lesson would be slow",
            ),
            C("I'm not sure what I'd change. Maybe run it on a bigger warehouse."),
            I("Can you sum up?"),
            C("It gives the weekly signups and how many of them came back in their second week."),
            I("Thank you, that's time."),
        ),
        absent=absent,
        deletable=("sc_join_cost",),
    )


def _sql_weak(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "ps_clarifies_edges": "The candidate asked nothing about users with no lessons or with several lessons.",
        "ps_states_plan": "Asked how the query would work, the candidate said they would work it out as they went.",
        "ps_compares_options": "The candidate never weighed two ways to write the query.",
        "co_keeps_users_without_lessons": "The final query uses an inner join, so users with no lessons are not counted.",
        "co_day_window": "The final query counts any lesson after day 7, not only days 7 to 13.",
        "co_counts_users_once": "The final query counts lessons, not users.",
        "co_monday_weeks": "The final query groups by the signup day, not by the week.",
        "co_rate_fraction": "The final query's rate is not rounded to 2 places and counts lessons over joined rows.",
        "qq_steps": "The final query is one select with no named steps.",
        "qq_names": "Three of the final query's four columns have no name of their own.",
        "qq_no_repeat": "The final query writes count(l.user_id) and count(u.user_id) twice each.",
        "ch_by_hand": "The candidate said the query was right because it ran without an error, and checked no number.",
        "ch_edge_case": "The candidate checked no edge case.",
        "cm_explains": "The candidate wrote both queries without saying what they were doing.",
        "cm_uses_hint_well": "After three hints the candidate never said how any of them changed the query.",
    }
    if senior:
        absent["co_recent_weeks"] = (
            "The candidate never said that the newest signup weeks have not had their whole second week."
        )
    return Story(
        problem="ds-second-week",
        job_level=job_level,
        tier="weak",
        started_at="2026-12-24T13:00:00Z" if senior else "2026-12-24T12:00:00Z",
        steps=(
            S("clarify"),
            C("OK, I'll just start writing."),
            I("Is there anything about the tables you would like to ask first?"),
            C("No, it looks simple enough."),
            S("plan"),
            I("How will the query work?"),
            C("I'll figure it out as I go."),
            S("query"),
            Code(SQL_WEAK_FIRST),
            I("What does this give you so far?"),
            C("Counts for each day."),
            H(1),
            C("I'm not sure what you mean."),
            H(2),
            C("OK."),
            Code(SQL_WEAK_CODE),
            H(3),
            C("I'll leave it like this. I'm out of ideas."),
            S("check"),
            I("How do you know the numbers are right?"),
            C("It runs without an error, so I think it's right."),
            I("We're out of time. Thank you."),
            Run("hidden"),
        ),
        absent=absent,
    )


# -- Conversion by variant from raw test data (pandas coding) -----------------------------------

CODING_STRONG_CODE = '''import pandas as pd


def conversion_by_variant(assignments: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    """Users, converted users and conversion rate for each variant of the test."""
    # One row per user and variant, at the earliest assignment. The inputs are never modified.
    first = assignments.groupby(["user_id", "variant"], as_index=False)["assigned_at"].min()
    in_one_variant = first.groupby("user_id")["variant"].transform("nunique") == 1
    first = first[in_one_variant]

    joined = first.merge(orders[["user_id", "ordered_at"]], on="user_id", how="left")
    joined["ordered_after"] = joined["ordered_at"] >= joined["assigned_at"]
    converted_per_user = joined.groupby(["variant", "user_id"])["ordered_after"].any()

    summary = converted_per_user.groupby(level="variant").agg(users="size", converted="sum")
    summary["converted"] = summary["converted"].astype(int)
    summary["rate"] = summary["converted"] / summary["users"]
    return summary.sort_index()
'''

CODING_MID_FIRST = """import pandas as pd


def conversion_by_variant(assignments, orders):
    merged = assignments.merge(orders, on="user_id", how="left")
    merged["converted"] = merged["ordered_at"] >= merged["assigned_at"]
    per_user = merged.groupby(["variant", "user_id"])["converted"].any().reset_index()
    result = per_user.groupby("variant").agg(users=("user_id", "count"), converted=("converted", "sum"))
    result["rate"] = result["converted"] / result["users"]
    return result.sort_index()
"""

CODING_MID_CODE = """import pandas as pd


def conversion_by_variant(assignments, orders):
    firsts = assignments.groupby(["user_id", "variant"], as_index=False)["assigned_at"].min()
    merged = firsts.merge(orders, on="user_id", how="left")
    merged["converted"] = merged["ordered_at"] >= merged["assigned_at"]
    per_user = merged.groupby(["variant", "user_id"])["converted"].any().reset_index()
    result = per_user.groupby("variant").agg(users=("user_id", "count"), converted=("converted", "sum"))
    result["converted"] = result["converted"].astype(int)
    result["rate"] = result["converted"] / result["users"]
    return result.sort_index()
"""

CODING_WEAK_FIRST = """import pandas as pd


def conversion_by_variant(assignments, orders):
    rows = []
    for v in ["control", "treatment"]:
        a = assignments[assignments["variant"] == v]
        c = len(orders[orders["user_id"].isin(a["user_id"])])
        rows.append({"variant": v, "users": len(a), "converted": c, "rate": c / len(a)})
    return pd.DataFrame(rows).set_index("variant")
"""

CODING_WEAK_CODE = """import pandas as pd


def conversion_by_variant(assignments, orders):
    assignments.drop_duplicates("user_id", inplace=True)
    rows = []
    for v in ["control", "treatment"]:
        a = assignments[assignments["variant"] == v]
        c = len(orders[orders["user_id"].isin(a["user_id"])])
        rows.append({"variant": v, "users": len(a), "converted": c, "rate": c / len(a)})
    return pd.DataFrame(rows).set_index("variant")
"""

SIGNIFICANCE_ASK = (
    "If time remains: how would you tell whether the gap between the two rates is more than chance?"
)


def _coding_strong(job_level: str) -> Story:
    senior = job_level == "senior"
    significance = "With these counts I'd use a two-proportion z-test, or give an interval for the difference in rates. If the interval for treatment minus control leaves out zero, the gap is unlikely to be chance."
    return Story(
        problem="ds-test-conversion",
        job_level=job_level,
        tier="strong",
        started_at="2026-12-24T15:00:00Z" if senior else "2026-12-24T14:00:00Z",
        steps=(
            S("clarify"),
            C(
                "Two questions before I start. If a user was put in control twice, do I take the earlier time? And a user who shows up in both control and treatment is dropped from both, not just one?",
                "ps_clarifies_rules",
                "a user who shows up in both control and treatment is dropped from both",
            ),
            I("Yes to both. The first assignment counts, and a user in both variants is left out."),
            C(
                "Edge cases I'll watch: a user with no orders, an order placed before the assignment, and an orders table with no rows at all.",
                "ps_names_edge_cases",
                "a user with no orders, an order placed before the assignment",
            ),
            S("approach"),
            C(
                "My steps: reduce assignments to each user's first time per variant, drop users with two variants, left join their orders, mark orders at or after the assignment, then group by variant.",
                "ps_states_approach",
                "reduce assignments to each user's first time per variant",
            ),
            C(
                "I could instead filter orders with a set of buyer ids, but that loses the assignment time, so a merge on user_id is the safer choice.",
                "ps_compares_options",
                "that loses the assignment time, so a merge on user_id is the safer choice",
            ),
            I("Go ahead."),
            S("code"),
            C(
                "First the groupby with min on assigned_at, then a transform with nunique to find users in one variant only.",
                "cm_explains_while_coding",
                "First the groupby with min on assigned_at",
            ),
            Code(
                CODING_STRONG_CODE,
                (
                    ("cq_no_input_change", "The inputs are never modified."),
                    ("co_first_assignment", '["assigned_at"].min()'),
                    ("cq_names", "in_one_variant = first.groupby"),
                    ("co_drops_both", 'transform("nunique") == 1'),
                    (
                        "cq_vectorised",
                        'first.merge(orders[["user_id", "ordered_at"]], on="user_id", how="left")',
                    ),
                    ("co_order_window", 'joined["ordered_at"] >= joined["assigned_at"]'),
                    ("co_users_once", '["ordered_after"].any()'),
                ),
            ),
            Run("visible"),
            C("All three visible tests pass."),
            S("test"),
            C(
                "I'll add my own case: user 1 in control twice, ordering between the two assignments, should still count as converted from the first one.",
                "te_own_case",
                "ordering between the two assignments, should still count as converted",
            ),
            C(
                "And an edge case: a user put in control and then treatment, who placed an order, must not appear in either row. I ran it and both rows show zero converted.",
                "te_edge_case",
                "a user put in control and then treatment, who placed an order, must not appear",
            ),
            *(
                (
                    C(
                        "Leaving those users out isn't free. If whatever puts people in both groups hits one kind of user more, the groups stop being comparable, so I'd report how many were dropped.",
                        "co_dropped_users_note",
                        "the groups stop being comparable",
                    ),
                )
                if senior
                else ()
            ),
            I(SIGNIFICANCE_ASK),
            C(significance, "cx_significance", "I'd use a two-proportion z-test")
            if senior
            else C(significance),
            S("wrap_up"),
            Run("hidden"),
            I("What does it cost for millions of rows?"),
            C(
                "The groupby and the merge each sort or hash every row once, so roughly n log n overall.",
                "cx_states_cost",
                "roughly n log n overall",
            ),
            C(
                "The merge is the memory cost: it makes one row per user and order, so with many orders per user it can be several times the size of assignments.",
                "cx_memory",
                "The merge is the memory cost",
            ),
            I("Can you sum up?"),
            C(
                "It returns users, converted users and the rate for each variant, counting a user once from their first assignment. Its limit is that it says nothing about order size or whether the gap is real.",
                "cm_summarises",
                "counting a user once from their first assignment",
            ),
            I("Thank you, that's time."),
        ),
        absent={},
        deletable=("cx_memory", "te_own_case"),
    )


def _coding_mid(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "ps_names_edge_cases": "The candidate named one edge case, a user with no orders.",
        "ps_compares_options": "The candidate never weighed two ways to do a step.",
        "co_drops_both": "The final code keeps users who were put in both variants and counts them in each.",
        "te_edge_case": "The candidate's own test was a user with two orders, not a user in both variants, a repeat assignment or an early order.",
        "cx_memory": "The candidate gave the time cost but said nothing about memory.",
        "cm_summarises": "The candidate said what the function returns but named no limit.",
    }
    if senior:
        absent["co_dropped_users_note"] = (
            "The candidate never discussed users who were in both variants."
        )
        absent["cx_significance"] = (
            "Asked how to judge the gap, the candidate said only to see which rate is bigger."
        )
    return Story(
        problem="ds-test-conversion",
        job_level=job_level,
        tier="mid",
        started_at="2026-12-24T17:00:00Z" if senior else "2026-12-24T16:00:00Z",
        steps=(
            S("clarify"),
            C(
                "If a user is assigned twice, which time counts?",
                "ps_clarifies_rules",
                "If a user is assigned twice, which time counts?",
            ),
            I("The first assignment counts."),
            C("A user with no orders should still count in users."),
            S("approach"),
            C(
                "I'll merge assignments with orders, flag orders after the assignment, and group by variant.",
                "ps_states_approach",
                "merge assignments with orders, flag orders after the assignment",
            ),
            S("code"),
            C(
                "Now the merge, and then a boolean column for orders after the assignment.",
                "cm_explains_while_coding",
                "Now the merge, and then a boolean column",
            ),
            Code(CODING_MID_FIRST),
            Run("visible"),
            C("The visible tests pass, but I'm not sure about the repeat rows. Can I have a hint?"),
            H(1),
            C(
                "So I should first reduce to one row per user and variant with the earliest time, then merge.",
                "cm_uses_hint_well",
                "reduce to one row per user and variant with the earliest time",
            ),
            Code(
                CODING_MID_CODE,
                (
                    ("co_first_assignment", '["assigned_at"].min()'),
                    ("cq_vectorised", 'firsts.merge(orders, on="user_id", how="left")'),
                    ("co_order_window", 'merged["ordered_at"] >= merged["assigned_at"]'),
                    ("cq_names", "per_user = merged.groupby"),
                    ("co_users_once", '["converted"].any()'),
                ),
            ),
            C(
                "The merge gives back a new frame, so the inputs stay as they were.",
                "cq_no_input_change",
                "so the inputs stay as they were",
            ),
            Run("visible"),
            S("test"),
            C(
                "I'll try a user with two orders after the assignment. They should count once, and they do.",
                "te_own_case",
                "a user with two orders after the assignment",
            ),
            I(SIGNIFICANCE_ASK),
            C("I'd compare the two rates and see which one is bigger."),
            S("wrap_up"),
            Run("hidden"),
            I("What does it cost for millions of rows?"),
            C(
                "It's about linear in rows for the merge and the groupby.",
                "cx_states_cost",
                "about linear in rows",
            ),
            I("Can you sum up?"),
            C("It gives users, converted users and the rate for each variant."),
            I("Thank you, that's time."),
        ),
        absent=absent,
        deletable=("te_own_case",),
    )


def _coding_weak(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "ps_clarifies_rules": "The candidate asked nothing about repeat assignments or users in both variants.",
        "ps_states_approach": "Asked for the steps, the candidate said they would start coding and see.",
        "ps_names_edge_cases": "The candidate named no edge case.",
        "ps_compares_options": "The candidate never weighed two ways to do a step.",
        "co_drops_both": "The final code keeps a user in both variants in whichever variant drop_duplicates leaves.",
        "co_first_assignment": "The final code keeps whichever row drop_duplicates finds first, not the earliest time.",
        "co_order_window": "The final code counts every order, including those before the assignment.",
        "co_users_once": "The final code counts orders, so a user with three orders counts three times.",
        "cq_names": "The final code names its variables v, a and c.",
        "cq_vectorised": "The final code loops over the variants in Python and builds rows by hand.",
        "cq_no_input_change": "The final code calls drop_duplicates with inplace=True on the caller's assignments.",
        "te_own_case": "The candidate wrote and described no test case.",
        "te_edge_case": "The candidate tested no edge case.",
        "cm_explains_while_coding": "The candidate wrote both versions without saying what they were doing.",
        "cm_uses_hint_well": "After three hints the candidate never said how any of them changed the code.",
    }
    if senior:
        absent["co_dropped_users_note"] = (
            "The candidate never discussed users who were in both variants."
        )
        absent["cx_significance"] = (
            "The candidate never said how to judge whether the gap is more than chance."
        )
    return Story(
        problem="ds-test-conversion",
        job_level=job_level,
        tier="weak",
        started_at="2026-12-24T19:00:00Z" if senior else "2026-12-24T18:00:00Z",
        steps=(
            S("clarify"),
            C("Looks clear. I'll start."),
            I("Anything about the rules you would like to check first?"),
            C("No, I think I get it."),
            S("approach"),
            I("What steps will you take?"),
            C("I'll just start coding and see."),
            S("code"),
            Code(CODING_WEAK_FIRST),
            I("How does this handle a user who appears more than once?"),
            C("Hmm, I don't know."),
            H(1),
            C("I'm still not sure."),
            H(2),
            C("OK, I'll try drop_duplicates."),
            Code(CODING_WEAK_CODE),
            H(3),
            C("I still don't get the timing part."),
            S("test"),
            I("Can you test any cases of your own?"),
            C("I don't have time to write more tests."),
            I("We're out of time. Thank you."),
            Run("hidden"),
        ),
        absent=absent,
    )


# -- Test a one-page checkout (case) ------------------------------------------------------------


def _case_strong(job_level: str) -> Story:
    senior = job_level == "senior"
    risks = (
        (
            C(
                "And I'd watch the test itself: if an error reloads the page and assigns people again, someone could be counted twice or see both versions.",
                "de_risks",
                "someone could be counted twice or see both versions",
            ),
        )
        if senior
        else ()
    )
    segments = (
        (
            C(
                "I'd also split by web and app, since the double assignment only hit the app. If the web alone shows no lift, that tells us a lot.",
                "an_segments",
                "I'd also split by web and app",
            ),
        )
        if senior
        else ()
    )
    return Story(
        problem="ds-checkout-test",
        job_level=job_level,
        tier="strong",
        started_at="2026-12-23T15:00:00Z" if senior else "2026-12-23T14:00:00Z",
        steps=(
            S("clarify"),
            C(
                "I'll start with what the change is for and how we count success today, then design the test, then read the results and decide.",
                "cm_plan_first",
                "then design the test, then read the results and decide",
            ),
            C(
                "What is the one-page checkout meant to fix, and for which customers?",
                "fr_goal",
                "What is the one-page checkout meant to fix",
            ),
            I("Fewer people giving up at checkout, on the web and in the app."),
            C(
                "Then my main metric is the share of people who reach checkout and place an order.",
                "fr_metric",
                "the share of people who reach checkout and place an order",
            ),
            C(
                "I'd count it per user, not per visit, over the test window, so someone who comes back three times doesn't count three times.",
                "fr_metric_definition",
                "I'd count it per user, not per visit",
            ),
            S("design"),
            C("How many people reach checkout, and what is the order rate today?"),
            I(
                "About 40,000 people reach checkout each week, and today 30% of them place an order."
            ),
            C("What's the smallest lift worth shipping?"),
            I(
                "The team would ship the change only if it raises that rate by at least 2 percentage points."
            ),
            C(
                "I'd split by user id, so each person always sees the same checkout, rather than by visit, where one person could see both.",
                "de_unit",
                "I'd split by user id, so each person always sees the same checkout",
            ),
            C(
                "For 30% to 32% at 5% significance and 80% power, that's roughly 16 times 0.21 over 0.02 squared, about 8,400 users per group, so one week of traffic is enough.",
                "de_sample_size",
                "about 8,400 users per group",
            ),
            C(
                "I'd still run it for two whole weeks, so every weekday and weekend is in both groups.",
                "de_full_weeks",
                "two whole weeks, so every weekday and weekend",
            ),
            C(
                "Guardrails: delivery problems, because I'd expect the time picker to move, and the average order value.",
                "de_guardrails",
                "Guardrails: delivery problems",
            ),
            C(
                "Before we see anything, my rule is to ship if the lift is at least 2 points and significant and no guardrail gets worse.",
                "de_decide_first",
                "ship if the lift is at least 2 points and significant",
            ),
            *risks,
            S("results"),
            I("The test has run. What would you like to know?"),
            C("How many users and orders did each group have?"),
            I(
                "Control had 40,000 users and 12,000 orders. Treatment had 41,200 users and 12,772 orders."
            ),
            C(
                "That's 30.0% against 31.0%, a lift of 1 point.",
                "an_lift",
                "That's 30.0% against 31.0%, a lift of 1 point",
            ),
            C(
                "With about 40,000 per group the standard error of the difference is about 0.3 points, so 1 point is about three standard errors and unlikely to be chance on its own.",
                "an_chance",
                "1 point is about three standard errors",
            ),
            C(
                "But a 50/50 split of 81,200 should give about 40,600 each, and 1,200 extra in treatment is far too many for chance. Until we know why, I don't trust these numbers. How were users assigned?",
                "an_sample_ratio",
                "1,200 extra in treatment is far too many for chance",
            ),
            I(
                "Some app users who saw an error and reloaded the page were assigned again, and counted twice, in treatment."
            ),
            C("How did the rate move over the two weeks?"),
            I(
                "In the test's first three days treatment's order rate was 33%. In its last four days it was 30.5%."
            ),
            C(
                "So the early lead was mostly novelty, and by the end treatment is barely above control's 30%.",
                "an_novelty",
                "the early lead was mostly novelty",
            ),
            C("What happened to delivery problems?"),
            I("Late-delivery complaints were 3.2% of orders in control and 4.1% in treatment."),
            C(
                "That's a real cost. The small lift in orders comes with almost a third more late-delivery complaints, which fits the time picker being lower on the page.",
                "an_guardrail_read",
                "almost a third more late-delivery complaints",
            ),
            *segments,
            S("decision"),
            I("Should the team ship it?"),
            C(
                "My decision is: don't ship, and run the test again.",
                "dc_decision",
                "don't ship, and run the test again",
            ),
            C(
                "Even taken at face value the lift is 1 point, half of the 2 points the team needs.",
                "dc_target",
                "half of the 2 points the team needs",
            ),
            C(
                "Next: fix the reload bug so a user is assigned once, move the time picker back up, and rerun for two full weeks with complaints as a guardrail.",
                "dc_next_step",
                "fix the reload bug so a user is assigned once",
            ),
            S("wrap_up"),
            I("Please sum up."),
            C(
                "In short, it's a test on the order rate per user, split by user id, with delivery guardrails. The results are untrustworthy because of the uneven split, the lift fades and complaints rise, so we fix the assignment and rerun.",
                "cm_summary",
                "The results are untrustworthy because of the uneven split",
            ),
            I("Thank you, that's time."),
        ),
        absent={},
        deletable=("an_novelty", "de_full_weeks"),
    )


def _case_mid(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "fr_metric_definition": "The candidate never said whether conversion is counted per user or per visit.",
        "de_sample_size": "The candidate said two weeks should be plenty without working out how many users the test needs.",
        "de_decide_first": "The candidate set no rule for shipping before the results.",
        "an_sample_ratio": "After the first hint the candidate called 40,000 and 41,200 about the same size and did not question the split.",
        "an_novelty": "The candidate never asked how the rate moved over the two weeks.",
        "dc_target": "The candidate never compared the 1 point lift with the 2 points the team needs.",
        "cm_summary": "The summary covered the result and the decision but not the design.",
    }
    if senior:
        absent["de_risks"] = "The candidate named no way the test itself could go wrong."
        absent["an_segments"] = "The candidate never asked about the web and the app separately."
    return Story(
        problem="ds-checkout-test",
        job_level=job_level,
        tier="mid",
        started_at="2026-12-23T17:00:00Z" if senior else "2026-12-23T16:00:00Z",
        steps=(
            S("clarify"),
            C(
                "I'll set the metric, design the test, then look at results.",
                "cm_plan_first",
                "set the metric, design the test, then look at results",
            ),
            C(
                "What's the goal of the new checkout?",
                "fr_goal",
                "What's the goal of the new checkout?",
            ),
            I("Fewer people giving up at checkout, on the web and in the app."),
            C(
                "I'll use conversion at checkout as the main metric.",
                "fr_metric",
                "conversion at checkout as the main metric",
            ),
            S("design"),
            C(
                "I'd randomise users, half and half, so nobody sees both.",
                "de_unit",
                "randomise users, half and half, so nobody sees both",
            ),
            C(
                "I'd run it for two weeks to cover both weekends.",
                "de_full_weeks",
                "two weeks to cover both weekends",
            ),
            C("Two weeks should be plenty of users."),
            C(
                "I'd also watch the average order value.",
                "de_guardrails",
                "watch the average order value",
            ),
            S("results"),
            I("The test has run. What would you like to know?"),
            C("What are the numbers?"),
            I(
                "Control had 40,000 users and 12,000 orders. Treatment had 41,200 users and 12,772 orders."
            ),
            C(
                "Control converts 30% and treatment 31%, so treatment is up 1 point.",
                "an_lift",
                "treatment is up 1 point",
            ),
            C(
                "With 40,000 a side, a point is well beyond noise, so it's significant.",
                "an_chance",
                "a point is well beyond noise",
            ),
            H(1),
            C("The groups are about the same size, 40 and 41 thousand, so that looks fine."),
            C("Did anything else change?"),
            I("Late-delivery complaints were 3.2% of orders in control and 4.1% in treatment."),
            C(
                "Complaints going from 3.2% to 4.1% worries me, because that could cost more than the extra orders.",
                "an_guardrail_read",
                "Complaints going from 3.2% to 4.1% worries me",
            ),
            S("decision"),
            I("Should the team ship it?"),
            C(
                "I'd ship it, but keep an eye on complaints.",
                "dc_decision",
                "I'd ship it, but keep an eye on complaints",
            ),
            C(
                "Next I'd look into why complaints rose, maybe the time picker.",
                "dc_next_step",
                "look into why complaints rose",
            ),
            S("wrap_up"),
            I("Please sum up."),
            C(
                "Treatment converts better and it's significant, so ship it with a check on complaints."
            ),
            I("Thank you, that's time."),
        ),
        absent=absent,
        deletable=("an_guardrail_read",),
    )


def _case_weak(job_level: str) -> Story:
    senior = job_level == "senior"
    absent = {
        "fr_goal": "Asked what the change is for, the candidate said only that it looks nicer.",
        "fr_metric": "The candidate never named a main metric, only whether people like the page.",
        "fr_metric_definition": "The candidate never said how any metric is counted.",
        "de_unit": "The candidate said to show the page to some people, without saying what is split.",
        "de_sample_size": "The candidate never worked out how many users or how long the test needs.",
        "de_full_weeks": "The candidate planned a few days, not whole weeks.",
        "de_guardrails": "The candidate named no metric that must not get worse.",
        "de_decide_first": "The candidate set no rule for shipping before the results.",
        "an_lift": "The candidate compared order counts, not rates, though the groups were of different sizes.",
        "an_chance": "The candidate never asked whether the difference could be chance.",
        "an_sample_ratio": "After two hints the candidate noted treatment had more users but did not treat it as a problem.",
        "an_novelty": "The candidate never asked how the rate moved over the two weeks.",
        "an_guardrail_read": "The candidate never asked about delivery problems or complaints.",
        "dc_next_step": "The candidate named no next step.",
        "dc_target": "The candidate never compared the result with the 2 points the team needs.",
        "cm_plan_first": "The candidate gave an answer before saying how they would work through the problem.",
    }
    if senior:
        absent["de_risks"] = "The candidate named no way the test itself could go wrong."
        absent["an_segments"] = "The candidate never asked about the web and the app separately."
    return Story(
        problem="ds-checkout-test",
        job_level=job_level,
        tier="weak",
        started_at="2026-12-23T19:00:00Z" if senior else "2026-12-23T18:00:00Z",
        steps=(
            S("clarify"),
            C("I'd just ship it. A one-page checkout is obviously better."),
            I("What would the change be for?"),
            C("It looks nicer."),
            I("How would you know whether it works?"),
            C("We'd see if people like it."),
            S("design"),
            I("How would you set up the test?"),
            C("Show the new page to some people for a few days and compare."),
            S("results"),
            I("The test has run. What would you like to know?"),
            C("Did more people buy?"),
            I(
                "Control had 40,000 users and 12,000 orders. Treatment had 41,200 users and 12,772 orders."
            ),
            C("Treatment had 12,772 orders and control 12,000, so treatment won by 772 orders."),
            H(1),
            C("The groups look fine to me."),
            H(2),
            C("OK, 41,200 and 40,000, so treatment just had more people. That's fine."),
            S("decision"),
            I("Should the team ship it?"),
            C(
                "Yes, ship it, it got more orders.",
                "dc_decision",
                "Yes, ship it, it got more orders",
            ),
            I("We're out of time. Thank you."),
        ),
        absent=absent,
        deletable=("dc_decision",),
    )


STORIES = tuple(
    make(job_level)
    for make in (
        _sql_weak,
        _sql_mid,
        _sql_strong,
        _case_weak,
        _case_mid,
        _case_strong,
        _coding_weak,
        _coding_mid,
        _coding_strong,
    )
    for job_level in ("mid", "senior")
)


if __name__ == "__main__":
    write_all(OUT)
