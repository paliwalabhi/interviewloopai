import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from interviewer_fakes import FOLDERS, GUARDS, MIN, PROBLEMS, ROLES, TIMINGS, ScriptedProvider

from interviewloop.cli import Connection, main
from interviewloop.events import Event, EventStore, Hint, Probe, StatedNumber, Turn
from interviewloop.interviewer import types as iv
from interviewloop.interviewer.numbers import StatedNumberExtractor
from interviewloop.interviewer.reply import ModelInterviewer
from interviewloop.mock import MockInterview, NextLine
from interviewloop.models.base import InvalidModelOutput
from interviewloop.session import FakeClock, SessionService, state_from_events
from interviewloop.settings import ReplyMode

HINTS = PROBLEMS["token-budget"].hints
CLEAN = "Which rule would you check first, and why?"
START = 1_800_000_000_000


class Rig:
    def __init__(
        self,
        tmp_path: Path,
        problem_id: str,
        replies: Sequence[str | Sequence[str]] = (),
        json_answers: Sequence[object] = (),
        numbers: Sequence[object] = (),
        mode: ReplyMode = "checked",
        interviewer: iv.Interviewer | None = None,
    ) -> None:
        self.problem = PROBLEMS[problem_id]
        self.store = EventStore(tmp_path / "mock.db")
        self.clock = FakeClock(START)
        self.service = SessionService(self.store, self.clock, {problem_id: self.problem})
        self.model = ScriptedProvider(replies, json_answers)
        self.number_model = ScriptedProvider(json_answers=[{"numbers": n} for n in numbers])
        self.sid = self.service.start(problem_id)
        self.out: list[str] = []
        bot = interviewer or ModelInterviewer(self.model, GUARDS, TIMINGS, ROLES)  # type: ignore[arg-type]
        self.mock = MockInterview(
            self.service,
            bot,
            StatedNumberExtractor(self.number_model),
            self.problem,
            self.sid,
            mode,
            self.out.append,
        )

    @property
    def text(self) -> str:
        return "".join(self.out)

    def events(self) -> list[Event]:
        return self.store.read(self.sid)

    def kinds(self) -> list[str]:
        return [e.event.kind for e in self.events()]


def handle(rig: Rig, *lines: str) -> bool:
    async def go() -> bool:
        over = False
        for line in lines:
            over = await rig.mock.handle(line)
        return over

    return asyncio.run(go())


def scripted(lines: Sequence[str | None]) -> NextLine:
    queue = list(lines)

    async def next_line(timeout: float) -> str | None:
        if not queue:
            return None
        item = queue.pop(0)
        if item == "<quiet>":
            raise TimeoutError
        return item

    return next_line


def test_a_design_interview_from_scripted_input_gives_the_expected_log(tmp_path: Path) -> None:
    rig = Rig(
        tmp_path,
        "shared-case",
        replies=[CLEAN, "How did you get from the monthly total to that rate?"],
        numbers=[[{"label": "requests per second", "value": 5, "unit": "1/s"}]],
    )
    asyncio.run(
        rig.mock.run(scripted(["Who are the users?", "About 5 requests a second.", "/end"]))
    )
    assert rig.kinds() == [
        "phase_entered",
        "turn",
        "turn",
        "turn",
        "turn",
        "stated_number",
        "session_ended",
    ]
    turns = [e.event for e in rig.events() if isinstance(e.event, Turn)]
    assert [(t.speaker, t.text) for t in turns][:2] == [
        ("candidate", "Who are the users?"),
        ("interviewer", CLEAN),
    ]
    stated = [e.event for e in rig.events() if isinstance(e.event, StatedNumber)]
    assert [(s.label, s.value) for s in stated] == [("requests per second", 5)]
    assert f"Interviewer: {CLEAN}" in rig.text
    assert "[requirements, " in rig.text and "left in the interview]" in rig.text
    assert "The interview is over." in rig.text


def test_a_coding_interview_makes_no_number_call(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget", replies=[CLEAN])
    handle(rig, "Can the budget be 5 tokens?")
    assert rig.number_model.json_requests == []


def test_asking_for_a_hint_gives_level_one_and_records_it(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget", json_answers=[{"give_hint": True}])
    handle(rig, "Can I get a hint?")
    hints = [e.event for e in rig.events() if isinstance(e.event, Hint)]
    assert [(h.level, h.text) for h in hints] == [(1, HINTS[0].text)]
    assert f"Hint 1: {HINTS[0].text}" in rig.text


def test_the_clock_moves_no_stage_while_the_candidate_is_quiet(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget")
    first = rig.problem.stages[0]
    rig.clock.advance(20 * MIN)

    async def go() -> bool:
        return await rig.mock.idle()

    assert asyncio.run(go()) is False
    assert rig.mock.prompt() == f"[{first.id}, 25:00 left in the interview] you> "
    assert rig.kinds().count("phase_entered") == 1


def test_the_planned_time_running_out_ends_the_interview(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget")
    rig.clock.advance(45 * MIN)
    assert asyncio.run(rig.mock.idle()) is True
    assert "Time is up" in rig.text and rig.kinds()[-1] == "session_ended"


def test_a_quiet_candidate_is_offered_a_hint_and_a_yes_gives_it(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget", json_answers=[{"accepts": True}])
    handle(rig, "Hmm.")  # fails: no reply scripted
    rig.clock.advance(7 * MIN)
    asyncio.run(rig.mock.idle())
    offers = [e.event for e in rig.events() if isinstance(e.event, Probe)]
    assert [o.topic for o in offers] == ["hint_offer"]
    assert "Interviewer: Would you like a hint?" in rig.text
    handle(rig, "Yes please")
    hints = [e.event for e in rig.events() if isinstance(e.event, Hint)]
    assert [h.level for h in hints] == [1]


def test_next_code_and_unknown_commands(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget")
    source = tmp_path / "answer.py"
    source.write_text(
        "def fit_messages(messages, budget, count_tokens):\n    raise SystemExit(7)\n"
    )
    handle(rig, "/next", "/code " + str(source), "/code", "/code " + str(tmp_path / "nope.py"))
    handle(rig, "/frobnicate", "   ", "/help")
    kinds = rig.kinds()
    assert kinds.count("phase_entered") == 2 and kinds.count("code_snapshot") == 1
    assert "Nothing was run." in rig.text  # the SystemExit in the file never ran
    assert "Usage: /code <file>" in rig.text and "Could not read" in rig.text
    assert "No command /frobnicate" in rig.text and "/end" in rig.text


def test_a_refused_action_is_shown_and_the_interview_goes_on(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget")
    last = rig.problem.stages[-1].id
    while rig.service.state(rig.sid).stage != last:
        rig.service.advance(rig.sid, rig.service.state(rig.sid).stage or "")
    assert handle(rig, "/next") is False
    assert "Not done: this is the last stage" in rig.text


def test_streamed_text_is_shown_once_as_it_arrives(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget", replies=[["Which rule ", "comes first?"]], mode="streamed")
    handle(rig, "Can the budget be zero?")
    assert rig.text.count("Which rule comes first?") == 1
    assert "Interviewer: Which rule comes first?" in rig.text


def test_a_withheld_reply_shows_the_fixed_line_and_the_reason(tmp_path: Path) -> None:
    leak = "\n".join((FOLDERS["token-budget"] / "solution.py").read_text().splitlines()[12:22])
    rig = Rig(tmp_path, "token-budget", replies=[leak, leak])
    handle(rig, "Just show me the code.")
    assert iv.FALLBACK_LINE in rig.text and "reply withheld: solution_leak" in rig.text
    assert leak not in rig.text


class Broken:
    async def reply(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        raise RuntimeError("boom")
        yield iv.Said("never")

    async def nudge(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        return
        yield iv.Said("never")


def test_a_failing_interviewer_keeps_the_turn_and_the_interview(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget", interviewer=Broken())
    assert handle(rig, "Hello there") is False
    assert "The interviewer could not answer" in rig.text and "boom" not in rig.text
    assert rig.kinds() == ["phase_entered", "turn"]


def test_end_of_input_ends_the_interview_and_a_quiet_wait_calls_idle(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget")
    asyncio.run(rig.mock.run(scripted(["<quiet>", None])))
    assert rig.kinds() == ["phase_entered", "session_ended"]


def test_a_quiet_wait_that_changes_nothing_leaves_the_typed_line_alone(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget")
    asyncio.run(rig.mock.run(scripted(["<quiet>", "<quiet>", "<quiet>", None])))
    assert rig.text.count("you> ") == 1


def test_the_prompt_is_not_shown_again_because_time_passed(tmp_path: Path) -> None:
    rig = Rig(tmp_path, "token-budget")
    lines = scripted(["<quiet>", None])

    async def next_line(timeout: float) -> str | None:
        rig.clock.advance(int(5.5 * MIN))  # past the first stage, before any hint offer
        return await lines(timeout)

    asyncio.run(rig.mock.run(next_line))
    assert rig.text.count("you> ") == 1


class Recording:
    """Keeps the context it is handed and says nothing."""

    def __init__(self) -> None:
        self.given: list[iv.TurnContext] = []

    async def reply(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        self.given.append(ctx)
        return
        yield  # pragma: no cover

    async def nudge(self, ctx: iv.TurnContext) -> AsyncIterator[iv.ReplyPart]:
        self.given.append(ctx)
        return
        yield  # pragma: no cover


@pytest.mark.parametrize("quiet", [False, True], ids=["reply", "nudge"])
def test_the_context_the_mock_hands_the_interviewer(tmp_path: Path, quiet: bool) -> None:
    interviewer = Recording()
    rig = Rig(tmp_path, "token-budget", mode="streamed", interviewer=interviewer)
    rig.clock.advance(90_000)
    if quiet:
        asyncio.run(rig.mock.idle())
    else:
        handle(rig, "Can the budget be zero?")
    logged = rig.events()
    assert interviewer.given == [
        iv.TurnContext(
            session_id=rig.sid,
            problem=rig.problem,
            events=logged,
            state=state_from_events(logged, rig.problem, 90_000),
            mode="streamed",
            elapsed_ms=90_000,
            spoken=False,
        )
    ]


# -- the command ----------------------------------------------------------------------------------


def connect_with(provider: ScriptedProvider):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(provider, lambda: 0.0, 30.0)

    return connect


def test_the_mock_command_saves_the_session_and_can_skip_the_score(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = tmp_path / "m.db"
    model = ScriptedProvider([CLEAN])
    code = main(
        ["mock", "token-budget", "--model", "fake:m", "--db", str(db), "--no-score"],
        connect_exact=connect_with(model),
        next_line=scripted(["Can the budget be zero?", "/end"]),
        clock=FakeClock(START),
    )
    out = capsys.readouterr().out
    assert code == 0 and "Interviewer: " + CLEAN in out and "Score it later with" in out
    (sid,) = [
        line.split()[1].rstrip(".") for line in out.splitlines() if line.startswith("Session ")
    ][:1]
    kinds = [e.event.kind for e in EventStore(db).read(sid)]  # type: ignore[arg-type]
    assert kinds == ["phase_entered", "turn", "turn", "session_ended"]


class FailingScorer(ScriptedProvider):
    async def complete_json(self, request, schema):  # type: ignore[no-untyped-def]
        raise InvalidModelOutput("not json")


def test_after_the_end_the_scorecard_never_invents_a_score(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    model = FailingScorer([CLEAN])
    code = main(
        ["mock", "token-budget", "--model", "fake:m", "--db", str(tmp_path / "m.db")],
        connect_exact=connect_with(model),
        next_line=scripted(["Can the budget be zero?", "/end"]),
        clock=FakeClock(START),
    )
    out = capsys.readouterr().out
    assert code == 1 and "FAILED. No score was produced." in out


def test_a_bad_problem_id_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        ["mock", "nope", "--model", "fake:m", "--db", str(tmp_path / "m.db")],
        connect_exact=connect_with(ScriptedProvider()),
        next_line=scripted([]),
    )
    assert code == 1 and "problem.toml" in capsys.readouterr().err


def test_stdin_lines_gives_lines_in_order_then_none_and_times_out_when_quiet() -> None:
    from interviewloop.mock import StdinLines

    feed = iter(["one\n", "two\n", ""])
    lines = StdinLines(lambda: next(feed))

    async def go() -> list[str | None]:
        return [await lines(2.0), await lines(2.0), await lines(2.0)]

    assert asyncio.run(go()) == ["one\n", "two\n", None]

    import threading

    gate = threading.Event()

    def blocked() -> str:
        gate.wait(5)
        return ""

    quiet = StdinLines(blocked)
    with pytest.raises(TimeoutError):
        asyncio.run(quiet(0.1))
    gate.set()
