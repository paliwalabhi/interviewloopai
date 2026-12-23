# ruff: noqa: E501  (the stories are sentences a candidate says, kept whole on one line)
"""Write the product manager planted sessions and their labels (docs/planted-sessions.md).

Run from the repository root: `uv run python fixtures/product-manager/make_sessions.py`. The
output is committed, and a test checks that it is what this script writes.

Each story below plants a behaviour. A candidate turn that shows a signal names that signal and
the words that show it, so the label comes from the planted behaviour, never from reading the
session afterwards. Every other signal of the rubric is either listed as absent with a reason,
or belongs to a stage the session never reached and is not assessed. The script stops if a
story leaves a signal out, names one its rubric does not have, or tags two signals on one turn.

The stories were written by an AI agent. The owner reviews every label before any model is run
against them.
"""

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from interviewloop.content_format import Rubric, load_problem_rubrics  # noqa: E402

OUT = Path(__file__).resolve().parent
PROBLEMS = ROOT / "content" / "problems"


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


Step = I | C | S | H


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


class StoryError(ValueError):
    """A story and its rubric do not agree."""


def _duration_ms(step: Step) -> int:
    if isinstance(step, C):
        return 8_000 + 400 * len(step.text.split())
    if isinstance(step, I):
        return 5_000 + 350 * len(step.text.split())
    if isinstance(step, H):
        return 15_000
    return 5_000


def build(story: Story) -> tuple[dict[str, object], dict[str, object]]:
    problem, rubrics = load_problem_rubrics(PROBLEMS / story.problem)
    rubric: Rubric = rubrics[story.job_level]  # type: ignore[index]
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
    for step in story.steps:
        if isinstance(step, S):
            reached.add(step.stage)
            events.append({"kind": "phase_entered", "phase": step.stage, "at_ms": at_ms})
        elif isinstance(step, H):
            events.append(
                {"kind": "hint", "level": step.level, "text": hints[step.level], "at_ms": at_ms}
            )
        elif isinstance(step, I):
            events.append(
                {"kind": "turn", "speaker": "interviewer", "text": step.text, "at_ms": at_ms}
            )
        else:
            events.append(
                {"kind": "turn", "speaker": "candidate", "text": step.text, "at_ms": at_ms}
            )
            if step.signal is not None:
                quote = step.quote if step.quote is not None else step.text
                if quote not in step.text:
                    raise StoryError(f"{story.name}: quote for {step.signal} is not in its turn")
                if step.signal in tagged:
                    raise StoryError(f"{story.name}: {step.signal} is tagged twice")
                tagged[step.signal] = {
                    "answer": "present",
                    "evidence": [{"seq": len(events), "quote": quote}],
                }
        at_ms += _duration_ms(step)

    known = {s.id for s in rubric.signals}
    for signal_id in set(tagged) | set(story.absent):
        if signal_id not in known:
            raise StoryError(f"{story.name}: {signal_id} is not a signal of {rubric.id}")
    signals: dict[str, object] = {}
    for signal in rubric.signals:
        if signal.id in tagged:
            if signal.id in story.absent:
                raise StoryError(f"{story.name}: {signal.id} is both shown and absent")
            signals[signal.id] = tagged[signal.id]
        elif signal.stage is not None and signal.stage not in reached:
            if signal.id in story.absent:
                raise StoryError(f"{story.name}: {signal.id} is in a stage never reached")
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


# -- Bring back the members who stopped coming (case) -------------------------------------------

LAPSED_MID_WEAK = Story(
    problem="pm-lapsed-members",
    job_level="mid",
    tier="weak",
    started_at="2026-12-23T09:00:00Z",
    steps=(
        S("clarify"),
        C(
            "I would build a new app for the library with badges and streaks, so people want to come back."
        ),
        I("Before we get to the app, is there anything you would like to know?"),
        C("Not really. Everyone is on their phone now, so the app is the main thing."),
        I("Who would the app be for?"),
        C("For all the members, young and old. Anyone with a library card."),
        S("users"),
        I("What stops those members from coming back today?"),
        C("I think the library feels a bit old fashioned and the books are not new enough."),
        H(1),
        C(
            "OK, I would start with people who used to borrow a lot and stopped, since they already know the library.",
            "us_picks_group",
            "start with people who used to borrow a lot and stopped",
        ),
        I("And what stops them?"),
        C("Probably the library does not run the right events for them any more."),
        S("ideas"),
        I("What could you build to bring them back?"),
        C("The app with badges, points for every loan and a leaderboard for each branch."),
        I("Is there any other way to meet their need?"),
        C("Push notifications in the same app, to remind them that the library exists."),
        H(2),
        C("They can already renew their loans in the app, so the badges would sit next to that."),
        S("choose"),
        I("Which of these would you build first, and what goes in the first version?"),
        C(
            "The badges app, because people like games. It has badges, points, the leaderboard, notifications and a new catalogue search."
        ),
        I("What would you cut if the team were half the size?"),
        C("I would keep all of it. Every part matters for the experience."),
        I("How would you know it worked?"),
        C("We would count how many people download the new app in the first month."),
        I("We are out of time there. Thank you."),
    ),
    absent={
        "go_asks_success": "The candidate proposed an app before asking or saying what success means for the library.",
        "go_asks_constraints": "The candidate never asked about the team, the budget or the time.",
        "us_states_need": "Asked what stops the group, the candidate named the library's books and events, not what stops the member.",
        "us_uses_fact": "The candidate asked for no facts and based the group on a guess.",
        "id_two_options": "Every idea was a feature of the same badges app.",
        "id_beyond_app": "Every idea was a screen in the app.",
        "pr_picks_one": "The candidate picked the badges app because people like games, without comparing it with another idea.",
        "pr_first_version": "The first version listed five features and left nothing out.",
        "pr_fits_team": "The candidate kept every feature when asked about a smaller team and never checked the plan against the team or the time.",
        "me_success_metric": "App downloads do not show members coming back.",
        "cm_structure": "The candidate started with a solution and never said how they would approach the question.",
        "cm_summary": "The candidate did not sum up before the end.",
    },
)

LAPSED_MID_MID = Story(
    problem="pm-lapsed-members",
    job_level="mid",
    tier="mid",
    started_at="2026-12-23T10:00:00Z",
    steps=(
        S("clarify"),
        C(
            "I will start with what the library wants, then pick the members to focus on, then look at ideas, then a first version and how to measure it.",
            "cm_structure",
            "then pick the members to focus on, then look at ideas",
        ),
        C(
            "What does success look like for the library: more visits, more loans, or more members renewing?",
            "go_asks_success",
            "What does success look like for the library",
        ),
        I(
            "More members who come back and borrow again. Visits fell by about a third over the last five years."
        ),
        C("Who are the members who stopped coming?"),
        I("Most members who stopped visiting are aged 25 to 40."),
        C("And do we know why they stopped?"),
        I(
            "In a survey, lapsed members most often said they had no time to visit during opening hours."
        ),
        S("users"),
        C(
            "Then I would focus on members aged 25 to 40 who used to borrow and stopped.",
            "us_picks_group",
            "focus on members aged 25 to 40 who used to borrow and stopped",
        ),
        C(
            "What stops them is that they work during the hours the branches are open, so they cannot get there.",
            "us_states_need",
            "they work during the hours the branches are open",
        ),
        C(
            "I chose them because the survey points at opening hours, and they are most of the people the library lost.",
            "us_uses_fact",
            "because the survey points at opening hours",
        ),
        I("Fine. Go on."),
        S("ideas"),
        C(
            "One idea is lockers outside each branch, so a member reserves a book in the app and collects it at any hour.",
            "id_beyond_app",
            "lockers outside each branch",
        ),
        C(
            "A second idea is a bigger ebook catalogue, so they can borrow without coming in at all.",
            "id_two_options",
            "A second idea is a bigger ebook catalogue",
        ),
        I("Anything else?"),
        C("Maybe a reading challenge in the app, but I think that helps them less."),
        S("choose"),
        C(
            "I would build the lockers first, because ebooks need licences the library does not control and the waiting lists are already long.",
            "pr_picks_one",
            "because ebooks need licences the library does not control",
        ),
        C(
            "The first version is reserve in the app and collect from a locker at two branches. It leaves out home delivery and any new catalogue features.",
            "pr_first_version",
            "It leaves out home delivery and any new catalogue features",
        ),
        I("What would you cut if the team were half the size?"),
        C("I am not sure. The lockers are the core of it, so I would try to keep them."),
        S("measure"),
        I("How would you know it worked?"),
        C(
            "I would track how many lapsed members borrow again within three months of the lockers opening.",
            "me_success_metric",
            "how many lapsed members borrow again within three months",
        ),
        I("What could go wrong?"),
        C(
            "Lockers could break or fill up, so I would open them at two branches and check them every week before adding more.",
            "me_names_risk",
            "Lockers could break or fill up",
        ),
        I("Thank you, that is time."),
    ),
    absent={
        "go_asks_constraints": "The candidate never asked about the team, the budget or the time.",
        "pr_fits_team": "Asked what they would cut with half the team, the candidate did not check the plan against the team or the six months.",
        "cm_summary": "The candidate did not sum up the user, the idea and the metric before the end.",
    },
    deletable=("me_names_risk",),
)

LAPSED_MID_STRONG = Story(
    problem="pm-lapsed-members",
    job_level="mid",
    tier="strong",
    started_at="2026-12-23T11:00:00Z",
    steps=(
        S("clarify"),
        C(
            "My plan is to agree the goal, choose who to serve, list a few ideas, pick one and shape it, and then say how we would measure it.",
            "cm_structure",
            "My plan is to agree the goal, choose who to serve",
        ),
        C(
            "First, what would count as success: members coming back to borrow, or more visits to the buildings?",
            "go_asks_success",
            "what would count as success",
        ),
        I(
            "Members who come back and borrow again. Visits fell by about a third over the last five years."
        ),
        C(
            "How big is the team, and how long do we have to ship something?",
            "go_asks_constraints",
            "How big is the team, and how long do we have",
        ),
        I("Two engineers and one designer for the next six months."),
        C("Which members stopped coming, and what do they say about why?"),
        I(
            "Most are aged 25 to 40. In a survey they most often said they had no time to visit during opening hours."
        ),
        S("users"),
        C(
            "I would serve lapsed members aged 25 to 40 first.",
            "us_picks_group",
            "serve lapsed members aged 25 to 40 first",
        ),
        C(
            "They cannot reach a branch while it is open, because the branches close before they finish work.",
            "us_states_need",
            "the branches close before they finish work",
        ),
        C(
            "The survey you gave me is why: opening hours were the reason they named most, and this age group is most of the drop.",
            "us_uses_fact",
            "opening hours were the reason they named most",
        ),
        S("ideas"),
        C(
            "Option one is a partnership with cafes or stations, where members pick up reserved books on their way home.",
            "id_beyond_app",
            "a partnership with cafes or stations",
        ),
        C(
            "Option two is a better ebook offer in the app, and option three is later opening at the busiest branches.",
            "id_two_options",
            "Option two is a better ebook offer in the app",
        ),
        I("Which would you choose?"),
        S("choose"),
        C(
            "I would choose pickup points over ebooks, because the ebook catalogue is small and the waiting lists are long, and over later opening, which costs staff every week.",
            "pr_picks_one",
            "I would choose pickup points over ebooks",
        ),
        C(
            "The first version is reserving in the app and collecting from three pickup points. It does not include returns at the pickup points or any new reading features.",
            "pr_first_version",
            "It does not include returns at the pickup points",
        ),
        C(
            "With two engineers for six months, reservation already exists in the app, so the work is the pickup choice and the partner hand-off, which fits.",
            "pr_fits_team",
            "With two engineers for six months",
        ),
        I("What would you cut if the team were half the size?"),
        C(
            "I would start with one pickup point and a printed list for the partner instead of a screen."
        ),
        S("measure"),
        C(
            "The main measure is loans per lapsed member in the three months after launch, against members of the same age near branches without a pickup point.",
            "me_success_metric",
            "loans per lapsed member in the three months after launch",
        ),
        C(
            "A risk is that partners lose books, so I would start with one partner, count missing books each week and agree who pays before we grow.",
            "me_names_risk",
            "A risk is that partners lose books",
        ),
        I("Anything to add before we finish?"),
        C(
            "To sum up: lapsed members aged 25 to 40, who cannot visit during opening hours, get pickup points near where they travel, and we judge it by their loans in the first three months.",
            "cm_summary",
            "To sum up: lapsed members aged 25 to 40",
        ),
        I("Thank you, that is time."),
    ),
    absent={},
    deletable=("go_asks_constraints", "me_names_risk"),
)

LAPSED_SENIOR_WEAK = Story(
    problem="pm-lapsed-members",
    job_level="senior",
    tier="weak",
    started_at="2026-12-23T12:00:00Z",
    steps=(
        S("clarify"),
        C(
            "Is the goal more visits, or more people borrowing again?",
            "go_asks_success",
            "Is the goal more visits, or more people borrowing again",
        ),
        I("More members who come back and borrow again."),
        C("Right. Then the answer is marketing. I would run a big campaign across the city."),
        I("Who is the campaign for?"),
        C("Everyone in the city, members and people who have never joined."),
        S("users"),
        I("Which members would you start with?"),
        C("All of them. A good campaign speaks to everybody."),
        H(1),
        C(
            "I would still go for everyone, with something for families, students and older people too."
        ),
        I("What stops them coming back today?"),
        C("The library does not advertise enough, so people forget it is there."),
        H(2),
        C("A website where you can book a study room would be nice too."),
        S("ideas"),
        I("What other ways are there to bring people back?"),
        C("Posters on buses, a social media account and a new logo for the library."),
        H(3),
        C("I see. Then the campaign could also say that the app can renew loans."),
        S("choose"),
        I("Which of these would you do first, and what is in it?"),
        C(
            "The campaign, because it reaches the most people. Posters, social media and the new logo all together."
        ),
        I("How would you measure success?"),
        C("By how many people see the posters and follow the account."),
        I("We have run out of time. Thank you."),
    ),
    absent={
        "go_asks_constraints": "The candidate never asked about the team, the budget or the time.",
        "us_picks_group": "The candidate said everyone, and after a hint still named every group at once.",
        "us_states_need": "The candidate said the library does not advertise, which is about the library, not what stops the member.",
        "us_uses_fact": "The candidate asked for no facts about who stopped visiting or why.",
        "id_two_options": "Every idea was part of one marketing campaign.",
        "id_beyond_app": "The candidate offered no idea that changes a service, the hours or a partnership; posters and a logo do not meet a need.",
        "pr_picks_one": "The candidate picked the campaign because it reaches the most people, without comparing it with another idea.",
        "pr_first_version": "The first version held everything and left nothing out.",
        "pr_fits_team": "The candidate never checked the plan against the team or the six months.",
        "me_success_metric": "Poster views and followers do not show members coming back.",
        "cm_structure": "The candidate never said how they would approach the question.",
        "cm_summary": "The candidate did not sum up before the end.",
    },
)

LAPSED_SENIOR_MID = Story(
    problem="pm-lapsed-members",
    job_level="senior",
    tier="mid",
    started_at="2026-12-23T13:00:00Z",
    steps=(
        S("clarify"),
        C(
            "Let me first agree what we are aiming for, then decide who we serve, then compare ideas, and finish with a first version and a measure.",
            "cm_structure",
            "Let me first agree what we are aiming for",
        ),
        C(
            "What result would the library call a success here?",
            "go_asks_success",
            "What result would the library call a success here",
        ),
        I("More members who come back and borrow again."),
        S("users"),
        C(
            "I would go after members in their late twenties and thirties who borrowed every month and then stopped.",
            "us_picks_group",
            "members in their late twenties and thirties who borrowed every month",
        ),
        C(
            "My guess is that they are short of time, and coming in to find a book takes an evening they do not have.",
            "us_states_need",
            "coming in to find a book takes an evening they do not have",
        ),
        I("Is that guess based on anything?"),
        C("It is what I see with my friends. I have not looked at any data yet."),
        S("ideas"),
        C(
            "The first idea is a reading list in the app that suggests books and lets them reserve in two taps.",
        ),
        C(
            "Another idea is an app feature that tells them when a reserved book is waiting, with a countdown so they come in time.",
            "id_two_options",
            "Another idea is an app feature that tells them when a reserved book is waiting",
        ),
        S("choose"),
        C(
            "I would build the reading list first, because the reminder only helps people who already reserve, and the list brings in people who do not.",
            "pr_picks_one",
            "because the reminder only helps people who already reserve",
        ),
        C(
            "Version one is suggestions on the home screen and two-tap reserve. I would leave out reviews and sharing with friends.",
            "pr_first_version",
            "I would leave out reviews and sharing with friends",
        ),
        I("What would you cut if the team were half the size?"),
        C("Probably the suggestions, and keep the faster reserve."),
        S("measure"),
        I("How would you know it worked?"),
        C(
            "The number of lapsed members who borrow at least one book a month again.",
            "me_success_metric",
            "lapsed members who borrow at least one book a month again",
        ),
        I("What could go wrong?"),
        C("I think it is low risk. It is a small change to an app people already have."),
        I("Thank you, that is time."),
    ),
    absent={
        "go_asks_constraints": "The candidate never asked about the team, the budget or the time.",
        "us_uses_fact": "The candidate said the need was a guess from friends and asked for no facts.",
        "id_beyond_app": "Both ideas were screens in the app.",
        "pr_fits_team": "The candidate never checked the first version against the two engineers or the six months.",
        "me_names_risk": "Asked what could go wrong, the candidate said it was low risk and named no risk.",
        "me_counter_metric": "The candidate named one metric and nothing to catch harm.",
        "cm_summary": "The candidate did not sum up before the end.",
    },
    deletable=("pr_first_version",),
)

LAPSED_SENIOR_STRONG = Story(
    problem="pm-lapsed-members",
    job_level="senior",
    tier="strong",
    started_at="2026-12-23T14:00:00Z",
    steps=(
        S("clarify"),
        C(
            "I will clarify the goal and the limits, choose a segment from the data, compare a few bets, cut one down to a first release, and end with metrics and risks.",
            "cm_structure",
            "choose a segment from the data, compare a few bets",
        ),
        C(
            "Is the library judged on visits through the door, or on members borrowing again, wherever they borrow?",
            "go_asks_success",
            "Is the library judged on visits through the door",
        ),
        I("On members who come back and borrow again."),
        C(
            "What do we have to work with: people, money and time?",
            "go_asks_constraints",
            "What do we have to work with: people, money and time",
        ),
        I("Two engineers and one designer for the next six months."),
        C("Who stopped coming, and what did they say?"),
        I(
            "Visits fell by about a third in five years. Most who stopped are aged 25 to 40, and they most often said they had no time to visit during opening hours."
        ),
        S("users"),
        C(
            "The segment I would take is working members aged 25 to 40 who used to borrow monthly.",
            "us_picks_group",
            "working members aged 25 to 40 who used to borrow monthly",
        ),
        C(
            "Their barrier is time: the branches are shut when they are free, in the evenings and on Sunday.",
            "us_states_need",
            "the branches are shut when they are free",
        ),
        C(
            "I am choosing them from your survey answer and the age split, not from a hunch, since that is where most of the third went.",
            "us_uses_fact",
            "from your survey answer and the age split",
        ),
        S("ideas"),
        C(
            "Bet one is evening and Sunday hours at the two busiest branches, paid for by closing on a quiet weekday morning.",
            "id_beyond_app",
            "evening and Sunday hours at the two busiest branches",
        ),
        C(
            "Bet two is self-service pickup lockers, and bet three is pushing ebooks harder in the app.",
            "id_two_options",
            "Bet two is self-service pickup lockers",
        ),
        S("choose"),
        C(
            "I would pick the lockers over new hours, because hours need staff agreements that take longer than six months, and over ebooks, which have long waiting lists.",
            "pr_picks_one",
            "I would pick the lockers over new hours",
        ),
        C(
            "The first release is reserve in the app and collect from lockers at two branches; I would hold back returns to the lockers and delivery for later.",
            "pr_first_version",
            "I would hold back returns to the lockers and delivery for later",
        ),
        C(
            "That fits two engineers and a designer in six months, because reserving already exists and the new work is the locker codes and the staff screen.",
            "pr_fits_team",
            "That fits two engineers and a designer in six months",
        ),
        S("measure"),
        C(
            "Success is the share of lapsed members aged 25 to 40 who borrow again within three months, compared with branches that have no lockers yet.",
            "me_success_metric",
            "the share of lapsed members aged 25 to 40 who borrow again",
        ),
        C(
            "As a guard, I would watch loans by members who still visit, in case staff time moves to the lockers and the desk gets worse.",
            "me_counter_metric",
            "I would watch loans by members who still visit",
        ),
        C(
            "The biggest risk is lockers full of books nobody collects, so the first version frees a locker after two days and we check the rate every week.",
            "me_names_risk",
            "lockers full of books nobody collects",
        ),
        I("Please wrap up."),
        C(
            "In short: working members aged 25 to 40 who cannot come during opening hours, lockers at two branches in six months, and we judge it by how many borrow again, with desk loans as the guard.",
            "cm_summary",
            "In short: working members aged 25 to 40",
        ),
        I("Thank you, that is time."),
    ),
    absent={},
    deletable=("go_asks_constraints", "me_counter_metric"),
)


# -- Fewer people are sharing on a neighbourhood app (case) -------------------------------------

SHARING_MID_WEAK = Story(
    problem="pm-sharing-drop",
    job_level="mid",
    tier="weak",
    started_at="2026-12-23T09:30:00Z",
    steps=(
        S("clarify"),
        C("People are probably just busy. It happens to every app."),
        I("Is there anything you want to know about the metric?"),
        C("No, I think it is clear. Fewer people post, so we need more posts."),
        S("split"),
        I("How would you break the drop down?"),
        C("I would not split it yet. I would first try to get people excited about posting again."),
        H(1),
        C("I think everyone is posting less, it is the whole app."),
        I("Anything else you would look at?"),
        C("Maybe how many people open the app, I am not sure."),
        S("causes"),
        I("What could be causing it?"),
        C(
            "It could be the summer holidays, when people are away, or the app got slower after an update.",
            "hy_internal_external",
            "It could be the summer holidays, when people are away, or the app got slower",
        ),
        I("How would you check those?"),
        C("I would ask the team what they think."),
        H(2),
        C("The steps are simple: open the app and post. I do not think they changed."),
        I("What about competitors?"),
        C("Yes, maybe a competitor launched. That could be it too."),
        H(3),
        C("I would look at that later. For now I would send everyone a push notification."),
        I("We need to stop here. Thank you."),
    ),
    absent={
        "cl_definition": "The candidate said the metric was clear and never asked or said how a weekly poster is counted.",
        "cl_size_timing": "The candidate never asked how big the drop is or when it began.",
        "bd_two_cuts": "The candidate said they would not split the drop and then said it was the whole app.",
        "bd_new_vs_returning": "The candidate said everyone is posting less and never compared people who posted before with new users.",
        "bd_funnel": "The candidate called the steps simple and never listed them or asked where people stop.",
        "hy_data_per_cause": "The candidate said they would ask the team, not what data would confirm or rule out a cause.",
        "hy_links_change": "The candidate never learned of the required photo, because they never asked what changed.",
        "cm_plan_first": "The candidate started with a guess and never said how they would work through the problem.",
    },
)

SHARING_MID_MID = Story(
    problem="pm-sharing-drop",
    job_level="mid",
    tier="mid",
    started_at="2026-12-23T10:30:00Z",
    steps=(
        S("clarify"),
        C(
            "I will pin down the metric, split the drop, list causes and checks, and then set a goal.",
            "cm_plan_first",
            "I will pin down the metric, split the drop",
        ),
        C(
            "Is a weekly poster anyone who posts at least one listing in a calendar week?",
            "cl_definition",
            "Is a weekly poster anyone who posts at least one listing",
        ),
        I("Yes, one listing or more in the week."),
        C(
            "How big is the fall, and over what time?",
            "cl_size_timing",
            "How big is the fall, and over what time",
        ),
        I("People posting a listing each week fell 18% over six weeks."),
        S("split"),
        C(
            "I would split it by Android against iOS, and by whether people browse less as well.",
            "bd_two_cuts",
            "by Android against iOS, and by whether people browse less",
        ),
        I("The drop is the same on Android and iOS. Browsing stayed about the same."),
        C(
            "Then I would compare people who had posted before with new users.",
            "bd_new_vs_returning",
            "compare people who had posted before with new users",
        ),
        I("The fall is largest among people who had posted before, not among new users."),
        S("causes"),
        C(
            "Inside the app, something in posting may have changed. Outside it, it may be the season, when people clear out less.",
            "hy_internal_external",
            "Outside it, it may be the season",
        ),
        C("Did anything change in the app around six or seven weeks ago?"),
        I("Seven weeks ago the app made a photo required for every new listing."),
        C(
            "That fits: regular posters who used to post quickly now have to take a photo, so some give up.",
            "hy_links_change",
            "regular posters who used to post quickly now have to take a photo",
        ),
        C("To check the season I would look at the same weeks last year."),
        S("goal"),
        I("What should the team aim to move next quarter?"),
        C(
            "Weekly posters among people who have posted before.",
            "go_names_goal",
            "Weekly posters among people who have posted before",
        ),
        I("By how much?"),
        C("Back to where it was, roughly. I would need to look at the data first."),
        S("wrap_up"),
        I("Please sum up."),
        C(
            "The likely cause is the required photo putting off regular posters, and first I would test making the photo optional again.",
            "cm_summary",
            "The likely cause is the required photo",
        ),
        I("Thank you."),
    ),
    absent={
        "bd_funnel": "The candidate asked whether posting changed but never listed the steps to post or asked where people stop.",
        "hy_data_per_cause": "The candidate said what data would check the season only. For the photo they asked the interviewer what changed, not what data would confirm it.",
        "go_target": "Asked how much, the candidate said back to where it was, roughly, with no number.",
    },
    deletable=("cl_size_timing",),
)

SHARING_MID_STRONG = Story(
    problem="pm-sharing-drop",
    job_level="mid",
    tier="strong",
    started_at="2026-12-23T11:30:00Z",
    steps=(
        S("clarify"),
        C(
            "My approach: confirm the metric, cut the drop a few ways, then causes with a check for each, then the goal.",
            "cm_plan_first",
            "My approach: confirm the metric, cut the drop a few ways",
        ),
        C(
            "How is a poster counted: one listing in seven days, and are deleted listings included?",
            "cl_definition",
            "How is a poster counted",
        ),
        I("One listing or more in the week. Deleted listings still count."),
        C(
            "When did it start falling, and by how much?",
            "cl_size_timing",
            "When did it start falling, and by how much",
        ),
        I("People posting a listing each week fell 18% over six weeks."),
        S("split"),
        C(
            "Two cuts first: by platform, and by posters against browsers.",
            "bd_two_cuts",
            "Two cuts first: by platform, and by posters against browsers",
        ),
        I("Same drop on Android and iOS. Browsing stayed about the same."),
        C(
            "Next, people who had posted before against new users.",
            "bd_new_vs_returning",
            "people who had posted before against new users",
        ),
        I("The fall is largest among people who had posted before."),
        C(
            "And the posting steps: open the form, add a title, add details, publish. Where do people drop out?",
            "bd_funnel",
            "open the form, add a title, add details, publish",
        ),
        I("Seven weeks ago the app made a photo required for every new listing."),
        S("causes"),
        C(
            "So a cause inside the app is that new photo step, and one outside is the time of year.",
            "hy_internal_external",
            "one outside is the time of year",
        ),
        C(
            "The photo would explain why it hits regular posters most, because they were used to posting in a few seconds.",
            "hy_links_change",
            "because they were used to posting in a few seconds",
        ),
        C(
            "To check the photo I would compare how many people abandon the form at the photo step, before and after; to check the season, the same weeks last year.",
            "hy_data_per_cause",
            "compare how many people abandon the form at the photo step",
        ),
        S("goal"),
        C(
            "The goal for next quarter is weekly posters among people who have posted before.",
            "go_names_goal",
            "weekly posters among people who have posted before",
        ),
        C(
            "I would aim to win back two thirds of the drop, so about 12% up from today.",
            "go_target",
            "win back two thirds of the drop",
        ),
        S("wrap_up"),
        C(
            "In sum, the required photo is the most likely cause, and the first thing I would do is test letting people post without a photo.",
            "cm_summary",
            "the required photo is the most likely cause",
        ),
        I("Thank you, that is time."),
    ),
    absent={},
    deletable=("bd_funnel", "go_target"),
)

SHARING_SENIOR_WEAK = Story(
    problem="pm-sharing-drop",
    job_level="senior",
    tier="weak",
    started_at="2026-12-23T12:30:00Z",
    steps=(
        S("clarify"),
        C(
            "How big is the drop?",
            "cl_size_timing",
            "How big is the drop",
        ),
        I("People posting a listing each week fell 18% over six weeks."),
        C("That is a lot. I would launch a referral reward straight away."),
        S("split"),
        I("Before a fix, how would you break the drop down?"),
        C("I would rather move fast. Breaking it down takes weeks."),
        H(1),
        C("It feels like the whole user base to me."),
        I("Anything about the posting itself?"),
        C("Posting is easy, so I do not think it is that."),
        H(2),
        C("Maybe the economy. People keep their things when money is tight."),
        S("causes"),
        I("How would you check that?"),
        C("I would read some news about the economy."),
        I("Any other cause?"),
        C("No, I am fairly sure it is the economy."),
        I("We have to stop there. Thank you."),
    ),
    absent={
        "cl_definition": "The candidate never asked or said how a weekly poster is counted.",
        "bd_two_cuts": "The candidate refused to break the drop down.",
        "bd_new_vs_returning": "The candidate called it the whole user base and never compared people who posted before with new users.",
        "bd_funnel": "The candidate said posting is easy and never listed the steps.",
        "hy_internal_external": "The candidate named only one cause, the economy, which is outside the app.",
        "hy_data_per_cause": "Reading news is not data that would confirm or rule out a cause, and there was only one cause.",
        "hy_links_change": "The candidate never learned of the required photo.",
        "cm_plan_first": "The candidate jumped to a fix and never said how they would work through the problem.",
    },
)

SHARING_SENIOR_MID = Story(
    problem="pm-sharing-drop",
    job_level="senior",
    tier="mid",
    started_at="2026-12-23T13:30:00Z",
    steps=(
        S("clarify"),
        C(
            "I would go step by step: the definition, the size, a breakdown, possible causes, and last a goal.",
            "cm_plan_first",
            "I would go step by step: the definition, the size",
        ),
        C(
            "What makes someone a weekly poster in this number?",
            "cl_definition",
            "What makes someone a weekly poster in this number",
        ),
        I("Posting one listing or more in a week."),
        C(
            "Was it a sudden fall, and how large?",
            "cl_size_timing",
            "Was it a sudden fall, and how large",
        ),
        I("It fell 18% over six weeks."),
        S("split"),
        C(
            "Let me cut it by device and by region.",
            "bd_two_cuts",
            "cut it by device and by region",
        ),
        I("The drop is the same on Android and iOS, and in every region."),
        C("Then it is not technical. It is something about the people."),
        S("causes"),
        C(
            "One cause could be a change we made in the product; another could be a rival app that pays people to post.",
            "hy_internal_external",
            "another could be a rival app that pays people to post",
        ),
        C(
            "For a product change I would look at the release notes against the date it began, and for a rival I would look at app store rankings in our cities.",
            "hy_data_per_cause",
            "look at the release notes against the date it began",
        ),
        I("Seven weeks ago the app made a photo required for every new listing."),
        C(
            "Photos make listings better, so I doubt that is the reason. I would look at the rival first."
        ),
        S("goal"),
        C(
            "The goal next quarter would be total weekly posters.",
            "go_names_goal",
            "The goal next quarter would be total weekly posters",
        ),
        I("How much would you expect it to move, and what else would you watch?"),
        C("I would not put a number on it yet, and I think one metric is enough."),
        S("wrap_up"),
        I("Please sum up."),
        C("We looked at a lot of things, and I would keep watching the numbers."),
        I("Thank you."),
    ),
    absent={
        "bd_new_vs_returning": "The candidate never compared people who had posted before with new users.",
        "bd_funnel": "The candidate never listed the posting steps or asked where people stop.",
        "hy_links_change": "Told about the required photo, the candidate dismissed it as the cause.",
        "go_guardrail": "The candidate said one metric is enough and named no metric to catch harm.",
        "go_target": "The candidate would not put a number on the goal.",
        "cm_summary": "Asked to sum up, the candidate named no cause and no first step.",
    },
    deletable=("hy_data_per_cause",),
)

SHARING_SENIOR_STRONG = Story(
    problem="pm-sharing-drop",
    job_level="senior",
    tier="strong",
    started_at="2026-12-23T14:30:00Z",
    steps=(
        S("clarify"),
        C(
            "I will check the metric is what we think, decompose it, form hypotheses with a test for each, and then propose a quarterly goal with a guardrail.",
            "cm_plan_first",
            "decompose it, form hypotheses with a test for each",
        ),
        C(
            "I would count a weekly poster as a person with at least one published listing in the week. Is that how the number is built?",
            "cl_definition",
            "I would count a weekly poster as a person with at least one published listing",
        ),
        I("Yes."),
        C(
            "Did it drop in one week, or slide, and by how much?",
            "cl_size_timing",
            "Did it drop in one week, or slide",
        ),
        I("It fell 18% over six weeks."),
        S("split"),
        C(
            "I would cut by platform, and by browsing against posting, to see whether demand fell too.",
            "bd_two_cuts",
            "I would cut by platform, and by browsing against posting",
        ),
        I(
            "The drop is the same on both platforms. Browsing stayed about the same, and posted listings are taken as often as before."
        ),
        C(
            "Then returning posters against first-time posters, because they behave very differently.",
            "bd_new_vs_returning",
            "returning posters against first-time posters",
        ),
        I("The fall is largest among people who had posted before."),
        C(
            "The posting flow is start a listing, add a title, add details, publish. I would want the drop-off at each step.",
            "bd_funnel",
            "I would want the drop-off at each step",
        ),
        C("Did any of those steps change around six weeks ago?"),
        I("Seven weeks ago the app made a photo required for every new listing."),
        S("causes"),
        C(
            "So in-product, the photo rule; out of product, seasonality or a rival marketplace.",
            "hy_internal_external",
            "out of product, seasonality or a rival marketplace",
        ),
        C(
            "The photo rule fits best: it came a week before the slide began, and it hurts returning posters most because they are used to posting in seconds.",
            "hy_links_change",
            "it came a week before the slide began",
        ),
        C(
            "To test the photo I would look at abandonment at the photo step; for seasonality, last year's same weeks; for a rival, whether our browsers dropped, which they did not.",
            "hy_data_per_cause",
            "for seasonality, last year's same weeks",
        ),
        S("goal"),
        C(
            "Next quarter's goal is weekly posters among returning posters.",
            "go_names_goal",
            "Next quarter's goal is weekly posters among returning posters",
        ),
        C(
            "I would target recovering 12 of the 18 points we lost.",
            "go_target",
            "recovering 12 of the 18 points we lost",
        ),
        C(
            "The guardrail is the share of listings that are never taken, so that easier posting does not fill the app with junk.",
            "go_guardrail",
            "the share of listings that are never taken",
        ),
        S("wrap_up"),
        C(
            "Summing up: the required photo most likely drove returning posters away, and first I would test making it optional with a nudge to add one.",
            "cm_summary",
            "Summing up: the required photo most likely drove",
        ),
        I("Thank you, that is time."),
    ),
    absent={},
    deletable=("go_guardrail", "bd_funnel"),
)


# -- Saying no to someone important (behavioural) -----------------------------------------------

SAYING_MID_WEAK = Story(
    problem="pm-saying-no",
    job_level="mid",
    tier="weak",
    started_at="2026-12-23T09:45:00Z",
    steps=(
        S("situation"),
        C("In general I always prioritise, so saying no is part of the job for me."),
        I("Can you tell me about one specific time?"),
        C("It happens all the time, with everyone. Usually we just explain the roadmap."),
        H(1),
        C("There were many, I find it hard to pick one."),
        H(2),
        C(
            "OK. Last spring the head of sales asked us to build a custom report for one big client.",
            "si_specific",
            "the head of sales asked us to build a custom report for one big client",
        ),
        I("Why did it matter to them?"),
        C("I do not really know. Sales always want things."),
        S("actions"),
        I("What did you do?"),
        C("We talked about it as a team and we said no."),
        I("What did you do yourself?"),
        C("We all agreed, so it was a team decision really."),
        I("Why did you say no?"),
        C("We just could not do it then."),
        I("Did you offer anything instead?"),
        C("No, we told them it was not on the roadmap."),
        I("We are out of time. Thank you."),
    ),
    absent={
        "si_stakes": "Asked why it mattered to the head of sales, the candidate said they did not know.",
        "ow_own_actions": "The candidate spoke only of we and a team decision, never of what they did.",
        "ow_steps": "The candidate described one step, a team talk, and no order of steps.",
        "ju_reason": "The candidate said only that they could not do it, with no goal, cost or risk.",
        "ju_options": "The candidate weighed no other option.",
        "st_alternative": "The candidate offered nothing instead of the no.",
    },
)

SAYING_MID_MID = Story(
    problem="pm-saying-no",
    job_level="mid",
    tier="mid",
    started_at="2026-12-23T10:45:00Z",
    steps=(
        S("situation"),
        C(
            "Last year our chief operating officer asked me to add a bulk export to the admin tool before a board meeting.",
            "si_specific",
            "our chief operating officer asked me to add a bulk export to the admin tool",
        ),
        I("Why did it matter so much to her?"),
        C(
            "She needed it to show the board how many orders each region handled, and she was being asked for that every month.",
            "si_stakes",
            "She needed it to show the board how many orders each region handled",
        ),
        S("actions"),
        I("What did you do?"),
        C(
            "I looked at what the export would take and found it needed a change to how orders are stored.",
            "ow_own_actions",
            "I looked at what the export would take",
        ),
        I("Then what?"),
        C(
            "Then I wrote a short note with the cost, and after that I took it to her in our weekly meeting.",
            "ow_steps",
            "Then I wrote a short note with the cost, and after that I took it to her",
        ),
        I("So why not do it?"),
        C(
            "We were in the middle of fixing a payment bug that was losing about one order in a hundred, so I said no.",
            "ju_reason",
            "fixing a payment bug that was losing about one order in a hundred",
        ),
        I("How did you tell her?"),
        C(
            "Instead I offered to pull the numbers for the board myself, by hand, from the database.",
            "st_alternative",
            "I offered to pull the numbers for the board myself",
        ),
        S("outcome"),
        I("What happened?"),
        C(
            "The payment fix shipped two weeks later and lost orders went to almost zero.",
            "re_result",
            "lost orders went to almost zero",
        ),
        I("And with her?"),
        C(
            "She was not happy at first, but after the board meeting she asked me to join her monthly review.",
            "st_relationship",
            "after the board meeting she asked me to join her monthly review",
        ),
        S("reflection"),
        I("What would you do differently?"),
        C("Honestly, I think I would do the same again. It worked out."),
        I("Thank you, that is time."),
    ),
    absent={
        "ju_options": "The candidate did not say they weighed doing part of the export or doing it later.",
        "re_different": "Asked what they would do differently, the candidate said they would do the same again.",
    },
    deletable=("st_relationship",),
)

SAYING_MID_STRONG = Story(
    problem="pm-saying-no",
    job_level="mid",
    tier="strong",
    started_at="2026-12-23T11:45:00Z",
    steps=(
        S("situation"),
        C(
            "In March our head of marketing asked me to move a referral feature ahead of everything, two weeks before a launch.",
            "si_specific",
            "our head of marketing asked me to move a referral feature ahead of everything",
        ),
        I("Why was it so important to her?"),
        C(
            "It mattered to her because her quarterly target was new sign-ups, and the campaign she had booked depended on it.",
            "si_stakes",
            "her quarterly target was new sign-ups",
        ),
        S("actions"),
        I("What did you do when the request came in?"),
        C(
            "I sat down with the engineers and costed the referral feature at three weeks.",
            "ow_own_actions",
            "I sat down with the engineers and costed",
        ),
        I("And then?"),
        C(
            "First I wrote down what would slip, then I met her with that list, and then I took the choice to our director with both of us in the room.",
            "ow_steps",
            "First I wrote down what would slip, then I met her with that list",
        ),
        I("Why not just move it up?"),
        C(
            "The launch was a checkout change worth about two percent more orders, so moving it risked more than the referral would bring.",
            "ju_reason",
            "so moving it risked more than the referral would bring",
        ),
        I("Did you consider anything in between?"),
        C(
            "I weighed doing a smaller referral link without rewards, which was two days of work, against doing the whole thing after the launch.",
            "ju_options",
            "a smaller referral link without rewards",
        ),
        I("So what did you tell her?"),
        C(
            "What I offered her was that small link in time for her campaign, and the full feature the sprint after the launch.",
            "st_alternative",
            "What I offered her was that small link in time for her campaign",
        ),
        S("outcome"),
        I("What happened in the end?"),
        C(
            "The checkout launch went out on the date and orders rose by about two percent; the small link brought in a few hundred sign-ups.",
            "re_result",
            "orders rose by about two percent",
        ),
        I("How are things with her now?"),
        C(
            "She told me later that seeing the trade-off written down made it easy to agree, and we now plan her campaigns together each quarter.",
            "st_relationship",
            "we now plan her campaigns together each quarter",
        ),
        S("reflection"),
        I("Looking back, what would you change?"),
        C(
            "Next time I would bring her into planning before the quarter starts, so the request does not arrive two weeks before a launch.",
            "re_different",
            "Next time I would bring her into planning before the quarter starts",
        ),
        I("Thank you, that is time."),
    ),
    absent={},
    deletable=("ju_options", "re_different"),
)

SAYING_SENIOR_WEAK = Story(
    problem="pm-saying-no",
    job_level="senior",
    tier="weak",
    started_at="2026-12-23T12:45:00Z",
    steps=(
        S("situation"),
        C("As a senior person I say no every day. It is about protecting the team."),
        I("Can you give me one time in particular?"),
        C("There are too many to choose from, honestly."),
        H(1),
        C("Probably when leadership wanted something for a big customer."),
        H(2),
        C("They wanted a feature, and we could not do it in that quarter."),
        I("Who asked, and what was the feature?"),
        C("Someone in leadership, I do not remember who. Some kind of integration."),
        I("Why did it matter to them?"),
        C("I never asked. Leadership asks for things all the time."),
        S("actions"),
        I("What did you do?"),
        C("We pushed back as a team. It did not feel right to us."),
        I("How did you decide?"),
        C("It was obvious. Nobody wanted to do it."),
        I("Did you consider any other way?"),
        C("Not really, a no is a no."),
        I("We have to stop there. Thank you."),
    ),
    absent={
        "si_specific": "The candidate could not say who asked or what exactly they asked for.",
        "si_stakes": "The candidate never said why the request mattered to the person who asked.",
        "ow_own_actions": "The candidate spoke only of the team pushing back, never of what they did.",
        "ow_steps": "The candidate described no steps they took.",
        "ju_reason": "The candidate said it did not feel right and nobody wanted to do it, with no goal, cost or risk.",
        "ju_options": "The candidate said a no is a no and weighed no other option.",
        "ju_evidence": "The candidate used no data or evidence to decide.",
        "st_alternative": "The candidate offered nothing instead of the no.",
    },
)

SAYING_SENIOR_MID = Story(
    problem="pm-saying-no",
    job_level="senior",
    tier="mid",
    started_at="2026-12-23T13:45:00Z",
    steps=(
        S("situation"),
        C(
            "Two years ago our CEO asked me to build a dashboard of live sales for the leadership offsite, three weeks out.",
            "si_specific",
            "our CEO asked me to build a dashboard of live sales for the leadership offsite",
        ),
        I("Why did he want it?"),
        C(
            "He wanted to show investors at the offsite that the new markets were growing.",
            "si_stakes",
            "He wanted to show investors at the offsite",
        ),
        S("actions"),
        I("What did you do first?"),
        C(
            "I asked the data team when sales from the new markets arrive, and they said a week late.",
            "ju_evidence",
            "they said a week late",
        ),
        I("And then?"),
        C(
            "Then I went to him the same day, and after that I put together something smaller for the offsite.",
            "ow_steps",
            "Then I went to him the same day, and after that",
        ),
        I("Whose decision was it?"),
        C(
            "I made the call myself not to build it. He could have overruled me, but he did not.",
            "ow_own_actions",
            "I made the call myself not to build it",
        ),
        I("Why was that a problem?"),
        C(
            "A live dashboard would have shown numbers that were a week old as if they were live, which could mislead investors.",
            "ju_reason",
            "which could mislead investors",
        ),
        I("What did you give him?"),
        C(
            "Instead of the dashboard I gave him a one-page summary of the last full month, with the delay explained.",
            "st_alternative",
            "a one-page summary of the last full month",
        ),
        S("outcome"),
        I("How did it turn out?"),
        C(
            "The offsite went fine and the summary was used again for the next two board packs.",
            "re_result",
            "the summary was used again for the next two board packs",
        ),
        I("How did it go with him afterwards?"),
        C("I am not sure, we did not talk about it again."),
        S("reflection"),
        I("What would you do differently?"),
        C("Nothing really. I think it went as well as it could."),
        I("Thank you, that is time."),
    ),
    absent={
        "ju_options": "The candidate did not say they weighed doing part of the dashboard or doing it later.",
        "st_relationship": "Asked how it went with the CEO, the candidate said they did not know.",
        "re_different": "Asked what they would do differently, the candidate said nothing.",
    },
    deletable=("re_result",),
)

SAYING_SENIOR_STRONG = Story(
    problem="pm-saying-no",
    job_level="senior",
    tier="strong",
    started_at="2026-12-23T14:45:00Z",
    steps=(
        S("situation"),
        C(
            "Last autumn our chief revenue officer asked me to commit a single sign-on feature to close one large enterprise deal by the end of the quarter.",
            "si_specific",
            "our chief revenue officer asked me to commit a single sign-on feature",
        ),
        I("Why did it matter to him?"),
        C(
            "The deal was the biggest of his year and his team's bonus depended on closing it that quarter.",
            "si_stakes",
            "his team's bonus depended on closing it that quarter",
        ),
        S("actions"),
        I("What did you do?"),
        C(
            "I asked the security engineers for an honest estimate and got eight weeks, not the four he hoped for.",
            "ow_own_actions",
            "I asked the security engineers for an honest estimate",
        ),
        I("What happened next?"),
        C(
            "Then I pulled our deal data, then I wrote a one-page trade-off, and after that I met him before taking it to the leadership meeting.",
            "ow_steps",
            "then I wrote a one-page trade-off, and after that I met him",
        ),
        I("What did you find?"),
        C(
            "The data showed only two other prospects had asked for single sign-on, while churn from slow page loads was costing us more each month than the deal was worth.",
            "ju_evidence",
            "only two other prospects had asked for single sign-on",
        ),
        I("So what did you decide?"),
        C(
            "So committing to eight weeks of single sign-on would have pushed back the speed work and put more revenue at risk than it brought in.",
            "ju_reason",
            "put more revenue at risk than it brought in",
        ),
        I("Was there a middle way?"),
        C(
            "I weighed a partial option, sign-in through one provider only, which took three weeks, against a firm date in the next quarter.",
            "ju_options",
            "sign-in through one provider only",
        ),
        I("What did you offer him?"),
        C(
            "What I offered him was a written date for the next quarter plus a call with me and the customer's security lead to agree the scope.",
            "st_alternative",
            "a written date for the next quarter plus a call with me",
        ),
        S("outcome"),
        I("How did it end?"),
        C(
            "The customer signed with the date in the contract, and the speed work cut churn by a fifth that quarter.",
            "re_result",
            "the speed work cut churn by a fifth that quarter",
        ),
        I("And how did he take it?"),
        C(
            "He now brings big deal requests to me early, and we review the pipeline together every two weeks.",
            "st_relationship",
            "we review the pipeline together every two weeks",
        ),
        S("reflection"),
        I("What would you do differently?"),
        C(
            "What I would change is sharing the estimate the same day, because I waited a week to have the full trade-off and he felt left out.",
            "re_different",
            "What I would change is sharing the estimate the same day",
        ),
        I("Thank you, that is time."),
    ),
    absent={},
    deletable=("ju_evidence", "st_relationship"),
)


STORIES = (
    LAPSED_MID_WEAK,
    LAPSED_MID_MID,
    LAPSED_MID_STRONG,
    LAPSED_SENIOR_WEAK,
    LAPSED_SENIOR_MID,
    LAPSED_SENIOR_STRONG,
    SHARING_MID_WEAK,
    SHARING_MID_MID,
    SHARING_MID_STRONG,
    SHARING_SENIOR_WEAK,
    SHARING_SENIOR_MID,
    SHARING_SENIOR_STRONG,
    SAYING_MID_WEAK,
    SAYING_MID_MID,
    SAYING_MID_STRONG,
    SAYING_SENIOR_WEAK,
    SAYING_SENIOR_MID,
    SAYING_SENIOR_STRONG,
)


if __name__ == "__main__":
    write_all(OUT)
