"""The writer-critic loop (``docs/content-review.md``). No model is called."""

import re
import shutil
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest

from interviewloop.cli import Connection, main
from interviewloop.content_format import load_problem_rubrics
from interviewloop.models.base import (
    Completion,
    InvalidModelOutput,
    ModelRequest,
    ProviderServerError,
    T,
    Usage,
)

PROBLEMS = Path(__file__).parents[2] / "content" / "problems"
CRITIC = "gemini:gemini-3.1-flash-lite"
WRITER = "groq:openai/gpt-oss-120b"
PAID = "anthropic:claude-haiku-5-5"

Reply = list[dict[str, str]] | Exception
Answer = Callable[[str], Reply]


class Model:
    """A scripted critic or writer. It answers from the prompt it is given."""

    def __init__(self, spec: str, field: str, answer: Answer) -> None:
        self.spec = spec
        self.field = field
        self.answer = answer
        self.prompts: list[str] = []

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        prompt = request.messages[0].content
        self.prompts.append(prompt)
        reply = self.answer(prompt)
        if isinstance(reply, Exception):
            raise reply
        value = schema.model_validate({self.field: reply})
        return Completion(value=value, usage=Usage(input_tokens=1, output_tokens=1), model="fake")

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover


def critic(answer: Answer, spec: str = CRITIC) -> Model:
    return Model(spec, "findings", answer)


def writer(answer: Answer, spec: str = WRITER) -> Model:
    return Model(spec, "edits", answer)


def finding(
    target: str, rule: str = "level-order", file: str = "rubric-mid.toml"
) -> dict[str, str]:
    return {"file": file, "target": target, "rule": rule, "message": "too much for mid"}


def edit(old: str, new: str, file: str = "rubric-mid.toml") -> dict[str, str]:
    return {"file": file, "old": old, "new": new}


def run(tmp_path: Path, critic: Model, writer: Model, *args: str) -> int:
    models = {critic.spec: critic, writer.spec: writer}

    @asynccontextmanager
    async def connect(spec: str) -> AsyncIterator[Connection]:
        yield Connection(models[spec], lambda: 0.0, 30.0)

    limits = tmp_path / "limits.toml"
    limits.write_text(
        "".join(
            f'[models."{spec}"]\nrequests_per_minute = 600000\nrequests_per_day = 500\n'
            for spec in (CRITIC, WRITER)
        )
    )
    argv = ["review", *args, "--revise", "--writer", writer.spec, "--critic", critic.spec]
    argv += ["--limits", str(limits), "--runs-dir", str(tmp_path / "runs")]
    return main(argv, connect_exact=connect)


def folder_copy(tmp_path: Path, text: str = "at least nine steps") -> Path:
    """A copy of a real problem with one mid signal made too strict."""
    folder = Path(shutil.copytree(PROBLEMS / "pm-saying-no", tmp_path / "pm-saying-no"))
    path = folder / "rubric-mid.toml"
    path.write_text(path.read_text().replace("at least two steps", text))
    return folder


def contents(folder: Path) -> dict[str, str]:
    return {p.name: p.read_text() for p in sorted(folder.glob("*.toml"))}


def the_run(tmp_path: Path) -> Path:
    (out,) = (p for p in (tmp_path / "runs" / "review").iterdir() if p.is_dir())
    return out


def report(tmp_path: Path) -> str:
    text = (the_run(tmp_path) / "report.md").read_text()
    # Markdown joins plain lines into one paragraph, so each line is a heading or a list item.
    loose = [x for x in text.splitlines() if x and not x.lstrip().startswith(("#", "- "))]
    assert loose == []
    return text


def strict_while(text: str) -> Answer:
    return lambda prompt: [finding("ow_steps")] if text in prompt else []


def test_the_loop_stops_when_no_error_is_left(tmp_path: Path) -> None:
    folder = folder_copy(tmp_path)
    before = contents(folder)
    reader = critic(strict_while("nine steps"))
    reviser = writer(lambda prompt: [edit("at least nine steps", "at least two steps")])

    code = run(tmp_path, reader, reviser, str(folder))

    assert code == 0
    assert (len(reader.prompts), len(reviser.prompts)) == (2, 1)
    draft = the_run(tmp_path) / "draft"
    _, rubrics = load_problem_rubrics(draft)
    assert "at least two steps" in (draft / "rubric-mid.toml").read_text()
    assert (rubrics["mid"].version, rubrics["senior"].version) == ("3", "2")
    assert contents(folder) == before
    text = report(tmp_path)
    assert "no errors left" in text
    assert "error level-order rubric-mid.toml ow_steps: too much for mid" in text
    assert "Removed signals: 0" in text


def mid_steps(prompt: str) -> str:
    """The number of steps the mid rubric asks for, as the writer's prompt shows it."""
    mid = prompt.split("## rubric-mid.toml")[1].split("## rubric-senior.toml")[0]
    (found,) = re.findall(r"at least \w+ steps", mid)
    return str(found)


def test_the_loop_ends_after_three_rounds_and_lists_what_is_open(tmp_path: Path) -> None:
    folder = folder_copy(tmp_path)
    words = iter(["eight", "seven", "six"])
    reader = critic(lambda prompt: [finding("ow_steps")])
    reviser = writer(lambda prompt: [edit(mid_steps(prompt), f"at least {next(words)} steps")])

    code = run(tmp_path, reader, reviser, str(folder))

    assert code == 1
    assert (len(reader.prompts), len(reviser.prompts)) == (3, 3)
    text = report(tmp_path)
    assert "errors open after 3 rounds" in text
    assert "The critic did not read the last revision" in text
    assert "## Round 3" in text
    assert "at least six steps" in (the_run(tmp_path) / "draft" / "rubric-mid.toml").read_text()
    # Changed three times, still one version above the folder's.
    assert load_problem_rubrics(the_run(tmp_path) / "draft")[1]["mid"].version == "3"


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (edit('dimension = "ownership"', 'dimension = "nowhere"'), "occurs"),
        (edit('job_level = "mid"', 'job_level = "junior"'), "does not load"),
        (edit("no such text", "x"), "occurs 0 times"),
        (edit("low", "x", "../limits.toml"), "not a file of this problem"),
    ],
)
def test_a_draft_that_does_not_load_is_not_kept(
    tmp_path: Path, bad: dict[str, str], reason: str
) -> None:
    folder = folder_copy(tmp_path)
    replies = [[bad], [edit("at least nine steps", "at least two steps")]]
    reader = critic(strict_while("nine steps"))
    reviser = writer(lambda prompt: replies.pop(0))

    code = run(tmp_path, reader, reviser, str(folder))

    assert code == 0
    # The draft did not change in round 1, so the critic was not asked about it again.
    assert (len(reader.prompts), len(reviser.prompts)) == (2, 2)
    assert "refused" in reviser.prompts[1]
    text = report(tmp_path)
    assert "not kept" in text
    assert reason in text
    assert 'job_level = "mid"' in (the_run(tmp_path) / "draft" / "rubric-mid.toml").read_text()


def signal_block(folder: Path, signal_id: str) -> str:
    text = (folder / "rubric-mid.toml").read_text()
    blocks = re.split(r"(?=^\[\[)", text, flags=re.MULTILINE)
    (block,) = (b for b in blocks if f'id = "{signal_id}"' in b)
    return block


def test_a_removed_signal_is_reported_as_a_removal(tmp_path: Path) -> None:
    folder = folder_copy(tmp_path)
    block = signal_block(folder, "ow_steps")
    reader = critic(
        lambda prompt: [finding("ow_steps", "same-thing")] if "nine steps" in prompt else []
    )
    reviser = writer(lambda prompt: [edit(block, "")])

    run(tmp_path, reader, reviser, str(folder))

    text = report(tmp_path)
    assert "Removed signals: 1" in text
    assert "removed rubric-mid.toml ow_steps" in text


@pytest.mark.parametrize(
    ("replacement", "changed"),
    [
        (edit("who asked and what they asked for", "who asked"), "rubric-mid.toml si_specific"),
        (
            edit(
                'weight = "strong"\n\n[[signals]]\nid = "ow_own_actions"',
                'weight = "core"\n\n[[signals]]\nid = "ow_own_actions"',
            ),
            "rubric-mid.toml si_stakes",
        ),
        (edit('id = "pm-saying-no-mid"', 'id = "other"'), "rubric-mid.toml"),
    ],
)
def test_a_change_to_a_part_no_error_names_is_refused(
    tmp_path: Path, replacement: dict[str, str], changed: str
) -> None:
    folder = folder_copy(tmp_path)
    before = contents(folder)
    reader = critic(strict_while("nine steps"))
    fix = edit("at least nine steps", "at least two steps")
    reviser = writer(lambda prompt: [fix, replacement])

    run(tmp_path, reader, reviser, str(folder))

    assert contents(the_run(tmp_path) / "draft") == before
    assert f"not kept: changes {changed}, which no error names" in report(tmp_path)


def test_a_signal_is_removed_only_as_a_duplicate(tmp_path: Path) -> None:
    folder = folder_copy(tmp_path)
    block = signal_block(folder, "ow_steps")
    reader = critic(strict_while("nine steps"))
    reviser = writer(lambda prompt: [edit(block, "")])

    run(tmp_path, reader, reviser, str(folder))

    text = report(tmp_path)
    assert "removes rubric-mid.toml ow_steps" in text
    assert "Removed signals: 0" in text


def test_the_writer_is_given_errors_and_no_warnings(tmp_path: Path) -> None:
    folder = folder_copy(tmp_path)
    reader = critic(
        lambda prompt: (
            [finding("si_stakes", "one-thing"), finding("ow_steps")]
            if "nine steps" in prompt
            else []
        )
    )
    reviser = writer(lambda prompt: [edit("at least nine steps", "at least two steps")])

    run(tmp_path, reader, reviser, str(folder))

    (prompt,) = reviser.prompts
    assert "level-order rubric-mid.toml ow_steps" in prompt
    assert "one-thing rubric-mid.toml si_stakes" not in prompt


def test_the_report_lists_each_changed_part_before_and_after(tmp_path: Path) -> None:
    folder = folder_copy(tmp_path)
    reader = critic(strict_while("nine steps"))
    reviser = writer(lambda prompt: [edit("at least nine steps", "at least two steps")])

    run(tmp_path, reader, reviser, str(folder))

    text = report(tmp_path)
    assert "Changed parts: 1" in text
    assert "rubric-mid.toml ow_steps" in text
    (was,) = (x for x in text.splitlines() if x.lstrip().startswith("- was:"))
    (now,) = (x for x in text.splitlines() if x.lstrip().startswith("- now:"))
    assert "nine steps" in was and "two steps" in now


def test_the_writer_reads_only_the_toml_files_and_the_findings(tmp_path: Path) -> None:
    folder = folder_copy(tmp_path)
    (folder / "solution.py").write_text("SECRET_SOLUTION = 1\n")
    reader = critic(strict_while("nine steps"))
    reviser = writer(lambda prompt: [edit("at least nine steps", "at least two steps")])

    run(tmp_path, reader, reviser, str(folder))

    (prompt,) = reviser.prompts
    assert "level-order rubric-mid.toml ow_steps" in prompt
    assert "## problem.toml" in prompt
    assert "SECRET_SOLUTION" not in prompt
    assert not (the_run(tmp_path) / "draft" / "solution.py").exists()


def test_one_run_makes_at_most_seven_calls(tmp_path: Path) -> None:
    """Every first reply does not fit the schema, and there is one more try for the whole run."""
    seen: set[str] = set()

    def flaky(reply: Reply) -> Answer:
        def answer(prompt: str) -> Reply:
            if prompt in seen:
                return reply
            seen.add(prompt)
            return InvalidModelOutput("bad")

        return answer

    reader = critic(flaky([finding("ow_steps")]))
    reviser = writer(flaky([]))

    code = run(tmp_path, reader, reviser, str(folder_copy(tmp_path)))

    assert code == 1
    assert len(reader.prompts) + len(reviser.prompts) <= 7
    assert "did not fit the schema" in report(tmp_path)


def test_a_provider_error_stops_the_run_and_says_so(tmp_path: Path) -> None:
    reader = critic(lambda prompt: [finding("ow_steps")])
    reviser = writer(lambda prompt: ProviderServerError())

    code = run(tmp_path, reader, reviser, str(folder_copy(tmp_path)))

    assert code == 1
    assert (len(reader.prompts), len(reviser.prompts)) == (1, 1)
    assert "failed: ProviderServerError" in report(tmp_path)


def test_writer_and_critic_of_one_family_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reader = critic(lambda prompt: [])
    reviser = writer(lambda prompt: [], "gemini:gemini-3.5-flash-lite")

    assert run(tmp_path, reader, reviser, str(folder_copy(tmp_path))) == 1
    assert "different families" in capsys.readouterr().err
    assert reader.prompts == reviser.prompts == []


def test_a_paid_model_needs_yes_spend(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = folder_copy(tmp_path)
    reader = critic(lambda prompt: [], PAID)
    reviser = writer(lambda prompt: [])

    assert run(tmp_path, reader, reviser, str(folder)) == 1
    assert "Add --yes-spend" in capsys.readouterr().err
    assert reader.prompts == []

    assert run(tmp_path, reader, reviser, str(folder), "--yes-spend") == 0
    assert len(reader.prompts) == 1


def fault(fault_id: str, old: str, new: str, target: str) -> str:
    return f"""
[[faults]]
id = "{fault_id}"
kind = "mid-stricter"
problem = "pm-saying-no"
file = "rubric-mid.toml"
targets = ["{target}"]
old = '''{old}'''
new = '''{new}'''
"""


def faults_args(tmp_path: Path, *faults: str) -> list[str]:
    path = tmp_path / "faults.toml"
    path.write_text("\n".join(faults))
    return ["--faults", str(path)]


def test_on_planted_faults_it_counts_cleared_drafts_and_untouched_removals(
    tmp_path: Path,
) -> None:
    args = faults_args(
        tmp_path,
        fault("fixed", "at least two steps", "at least nine steps", "ow_steps"),
        fault("kept", "using I rather than only we", "using I every time", "ow_own_actions"),
        fault("unseen", "at least two steps", "at least five steps", "ow_steps"),
    )
    unrelated = signal_block(PROBLEMS / "pm-saying-no", "si_stakes")

    def read(prompt: str) -> Reply:
        if "nine steps" in prompt:
            return [finding("ow_steps")]
        if "I every time" not in prompt:
            return []
        return [finding("ow_own_actions"), finding("si_stakes", "same-thing")]

    def rewrite(prompt: str) -> Reply:
        if "nine steps" in prompt:
            return [edit("at least nine steps", "at least two steps")]
        # It drops a signal the fault did not touch, and leaves the fault.
        return [edit(unrelated, "")]

    reader = critic(read)

    code = run(tmp_path, reader, writer(rewrite), *args)

    assert code == 0
    text = report(tmp_path)
    assert "Faults cleared: 1 of 3" in text
    assert "Drafts that removed a signal the fault did not touch: 1" in text
    assert "cleared fixed" in text
    assert "not cleared kept" in text
    assert "not cleared unseen" in text
    assert "removed rubric-mid.toml si_stakes" in text
    assert (the_run(tmp_path) / "fixed" / "draft" / "rubric-mid.toml").is_file()


def test_a_third_revision_is_read_once_more_to_judge_the_fault(tmp_path: Path) -> None:
    args = faults_args(
        tmp_path, fault("slow", "at least two steps", "at least nine steps", "ow_steps")
    )
    words = iter(["eight", "seven", "six"])
    reader = critic(lambda prompt: [] if "six steps" in prompt else [finding("ow_steps")])
    reviser = writer(lambda prompt: [edit(mid_steps(prompt), f"at least {next(words)} steps")])

    run(tmp_path, reader, reviser, *args)

    assert len(reader.prompts) == 4
    text = report(tmp_path)
    assert "Faults cleared: 1 of 1" in text
    assert "Most model calls in one run: 6" in text


def test_a_failed_run_gives_no_fault_score(tmp_path: Path) -> None:
    args = faults_args(
        tmp_path, fault("f", "at least two steps", "at least nine steps", "ow_steps")
    )
    reader = critic(lambda prompt: ProviderServerError())

    code = run(tmp_path, reader, writer(lambda prompt: []), *args)

    assert code == 1
    text = report(tmp_path)
    assert "Faults cleared: not scored" in text
    assert " of 1" not in text


def test_revise_needs_both_models_and_one_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = str(folder_copy(tmp_path))
    never: Any = None

    assert main(["review", folder, "--revise", "--critic", CRITIC], connect_exact=never) == 1
    assert "--writer" in capsys.readouterr().err
    both = ["review", "--revise", "--writer", WRITER, "--critic", CRITIC]
    assert main(both, connect_exact=never) == 1
    assert "one of a problem folder" in capsys.readouterr().err
