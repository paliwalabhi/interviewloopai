"""The model critic and the planted faults (``docs/content-review.md``). No model is called."""

import shutil
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from interviewloop.cli import Connection, main
from interviewloop.models.base import (
    Completion,
    InvalidModelOutput,
    ModelRequest,
    ProviderServerError,
    T,
    Usage,
)
from interviewloop.review import review_folder
from interviewloop.review.critic import parts
from interviewloop.review.faults import apply_fault, load_faults

ROOT = Path(__file__).parents[2]
PROBLEMS = ROOT / "content" / "problems"
FIXTURES = ROOT / "fixtures" / "review"
FREE = "gemini:gemini-3.1-flash-lite"
PAID = "anthropic:claude-haiku-5-5"

Item = dict[str, str]
Answer = Callable[[str], list[Item] | Exception]


def item(file: str, target: str, rule: str = "clear-bar") -> Item:
    return {"file": file, "target": target, "rule": rule, "message": "the bar\nis unclear"}


class Critic:
    """Answers from the prompt it is given, so a test can treat a changed folder differently."""

    spec = FREE

    def __init__(self, answer: Answer) -> None:
        self.answer = answer
        self.requests: list[ModelRequest] = []

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self.requests.append(request)
        reply = self.answer(request.messages[0].content)
        if isinstance(reply, Exception):
            raise reply
        value = schema.model_validate({"findings": reply})
        return Completion(value=value, usage=Usage(input_tokens=1, output_tokens=1), model="fake")

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover


def run(tmp_path: Path, critic: Critic, *args: str) -> int:
    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(critic, lambda: 0.0, 30.0)

    limits = tmp_path / "limits.toml"
    limits.write_text(f'[models."{FREE}"]\nrequests_per_minute = 600000\nrequests_per_day = 500\n')
    argv = ["review", *args, "--limits", str(limits), "--runs-dir", str(tmp_path / "runs")]
    return main(argv, connect_exact=connect)


def saved_report(tmp_path: Path) -> str:
    (report,) = (tmp_path / "runs" / "review").glob("*/report.md")
    return report.read_text(encoding="utf-8")


def assert_renders_as_lines(report: str) -> None:
    """Markdown joins plain lines into one paragraph, so each line is a heading or a list item."""
    marks = ("#", "- ")
    loose = [x for x in report.splitlines() if x and not x.lstrip().startswith(marks)]
    assert loose == []


def folder_copy(tmp_path: Path, name: str = "pm-saying-no") -> Path:
    return Path(shutil.copytree(PROBLEMS / name, tmp_path / "problems" / name))


def fault_file(tmp_path: Path, *faults: str) -> Path:
    path = tmp_path / "faults.toml"
    path.write_text("\n".join(faults), encoding="utf-8")
    return path


def fault(fault_id: str, old: str, new: str, target: str = "ow_steps") -> str:
    return f"""
[[faults]]
id = "{fault_id}"
kind = "mid-stricter"
problem = "pm-saying-no"
file = "rubric-mid.toml"
targets = ["{target}"]
old = '{old}'
new = '{new}'
"""


def test_critic_reads_problem_and_rubrics_but_never_tests_or_solutions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = folder_copy(tmp_path, "token-budget")
    (folder / "solution.py").write_text("SECRET_SOLUTION = 1\n")
    critic = Critic(lambda prompt: [item("rubric.toml", "co_keeps_order")])

    code = run(tmp_path, critic, str(folder), "--critic", FREE)

    (request,) = critic.requests
    prompt = request.messages[0].content
    assert "[co_keeps_order]" in prompt
    assert "[hint-level-1] What happens to a tool call" in prompt
    assert "SECRET_SOLUTION" not in prompt
    assert "def test_" not in prompt
    out = capsys.readouterr().out
    assert "error clear-bar rubric.toml co_keeps_order: the bar is unclear" in out
    assert code == 1
    assert "co_keeps_order: the bar is unclear" in saved_report(tmp_path)


def test_a_finding_on_a_file_or_target_that_does_not_exist_is_dropped_and_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = folder_copy(tmp_path)
    critic = Critic(
        lambda prompt: [item("rubric-mid.toml", "no_such_signal"), item("rubric.toml", "ow_steps")]
    )

    code = run(tmp_path, critic, str(folder), "--critic", FREE)

    out = capsys.readouterr().out
    assert "Dropped findings (no such file or target): 2" in out
    assert "error clear-bar" not in out
    assert_renders_as_lines(saved_report(tmp_path))
    assert code == 0


def test_the_report_counts_caught_faults_and_findings_on_unchanged_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    faults = fault_file(
        tmp_path,
        fault("seen", "at least two steps", "at least nine steps"),
        fault(
            "unseen", "using I rather than only we", "using I in every sentence", "ow_own_actions"
        ),
    )

    def answer(prompt: str) -> list[Item]:
        if "at least nine steps" in prompt:
            return [item("rubric-mid.toml", "ow_steps", "level-order")]
        return [item("rubric-mid.toml", "si_stakes"), item("rubric-mid.toml", "nothing")]

    critic = Critic(answer)

    code = run(tmp_path, critic, "--faults", str(faults), "--critic", FREE)

    out = capsys.readouterr().out
    assert code == 0
    assert len(critic.requests) == 3  # one unchanged folder and two faults
    assert "Faults caught: 1 of 2" in out
    assert "caught seen" in out
    assert "missed unseen" in out
    assert "Findings on unchanged content: 1 over 2 rubrics (0.50 per rubric)" in out
    assert "Dropped findings (no such file or target): 2" in out
    assert f"Model: {FREE}" in out
    assert "Prompt: " in out
    assert "Paid spend this run $0.0000" in out
    assert saved_report(tmp_path) in out
    assert_renders_as_lines(saved_report(tmp_path))


def test_the_right_target_under_another_rule_is_not_a_catch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    faults = fault_file(tmp_path, fault("f", "at least two steps", "at least nine steps"))
    critic = Critic(lambda prompt: [item("rubric-mid.toml", "ow_steps", "clear-bar")])

    run(tmp_path, critic, "--faults", str(faults), "--critic", FREE)

    out = capsys.readouterr().out
    assert "Faults caught: 0 of 1" in out
    assert "Target named under another rule: 1" in out
    assert "missed f" in out


def test_a_catch_that_the_unchanged_folder_also_gets_is_marked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    faults = fault_file(tmp_path, fault("f", "at least two steps", "at least nine steps"))
    critic = Critic(lambda prompt: [item("rubric-mid.toml", "ow_steps", "level-order")])

    run(tmp_path, critic, "--faults", str(faults), "--critic", FREE)

    assert "also named on the unchanged folder" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("old", "new", "complaint"),
    [
        ("text that is not there", "x", "occurs 0 times"),
        ("Did the candidate", "Did they", "occurs 10 times"),
        (
            'dimension = "ownership"\nquestion = "Did the candidate say what they themselves',
            'dimension = "nowhere"\nquestion = "Did the candidate say what they themselves',
            "does not load",
        ),
    ],
)
def test_a_fault_that_does_not_apply_stops_the_run_before_any_call(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], old: str, new: str, complaint: str
) -> None:
    good = fault("good", "at least two steps", "at least nine steps")
    bad = fault("bad", "placeholder", "other").replace("'placeholder'", f"'''{old}'''")
    faults = fault_file(tmp_path, good, bad.replace("'other'", f"'''{new}'''"))
    critic = Critic(lambda prompt: [])

    code = run(tmp_path, critic, "--faults", str(faults), "--critic", FREE)

    assert code == 1
    err = capsys.readouterr().err
    assert "bad" in err
    assert complaint in err
    assert critic.requests == []


def test_a_fault_whose_target_is_not_in_the_folder_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    faults = fault_file(tmp_path, fault("f", "at least two steps", "nine steps", "ow_step"))
    critic = Critic(lambda prompt: [])

    assert run(tmp_path, critic, "--faults", str(faults), "--critic", FREE) == 1
    assert "no target 'ow_step'" in capsys.readouterr().err
    assert critic.requests == []


def test_an_absent_faults_file_is_named(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    critic = Critic(lambda prompt: [])
    missing = tmp_path / "faults-held.toml"

    assert run(tmp_path, critic, "--faults", str(missing), "--critic", FREE) == 1
    assert f"no faults file at {missing}" in capsys.readouterr().err
    assert critic.requests == []


def test_a_paid_model_needs_yes_spend(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    critic = Critic(lambda prompt: [])
    folder = folder_copy(tmp_path)

    assert run(tmp_path, critic, str(folder), "--critic", PAID) == 1
    assert "Worst case $0.01. Add --yes-spend" in capsys.readouterr().err
    assert critic.requests == []

    assert run(tmp_path, critic, str(folder), "--critic", PAID, "--yes-spend") == 0
    assert len(critic.requests) == 1


@pytest.mark.parametrize(
    "failure", [ProviderServerError(), InvalidModelOutput("model output did not fit the schema")]
)
def test_a_failed_call_gives_no_score(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], failure: Exception
) -> None:
    faults = fault_file(tmp_path, fault("f", "at least two steps", "at least nine steps"))
    critic = Critic(lambda prompt: failure if "nine steps" in prompt else [])

    code = run(tmp_path, critic, "--faults", str(faults), "--critic", FREE)

    out = capsys.readouterr().out
    assert code == 1
    assert "Faults caught: not scored" in out
    assert "failed f: " in out
    assert " of 1" not in out


def test_a_reply_that_does_not_fit_gets_one_more_try(tmp_path: Path) -> None:
    replies: list[list[Item] | Exception] = [InvalidModelOutput("bad"), []]
    critic = Critic(lambda prompt: replies.pop(0))

    assert run(tmp_path, critic, str(folder_copy(tmp_path)), "--critic", FREE) == 0
    assert len(critic.requests) == 2


@pytest.mark.parametrize("path", sorted(FIXTURES.glob("faults-*.toml")), ids=lambda p: p.name)
def test_committed_faults_apply_and_the_rules_do_not_catch_them(tmp_path: Path, path: Path) -> None:
    faults = load_faults(path)

    assert len(faults) == 10
    for planted in faults:
        changed = apply_fault(planted, PROBLEMS, tmp_path / planted.id)
        assert set(review_folder(changed)) == set(review_folder(PROBLEMS / planted.problem))
        named = {(p.file, p.target) for p in parts(changed)}
        assert all((planted.file, target) in named for target in planted.targets)


def test_the_tuning_faults_are_committed_and_cover_every_kind() -> None:
    faults = load_faults(FIXTURES / "faults-tune.toml")

    assert {f.kind for f in faults} == {
        "wrong-range",
        "unprovable-signal",
        "mid-stricter",
        "same-thing",
        "contradiction",
        "hint-gives-away",
    }
