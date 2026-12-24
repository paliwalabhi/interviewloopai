"""Ask the critic about several folders, and write the report."""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from interviewloop.models.base import InvalidModelOutput, Provider, ProviderError
from interviewloop.review.critic import PROMPT_HASH, Reading, criticise
from interviewloop.review.faults import Fault
from interviewloop.review.findings import Finding

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Failed:
    reason: str


Outcome = Reading | Failed


async def read_folders(
    provider: Provider, folders: Mapping[str, Path], on_call: Callable[[], None]
) -> dict[str, Outcome]:
    """One reading per named folder. A reply that does not fit fails its folder only. Any other
    provider error, such as a spent cap or a used quota, stops the calls."""
    done: dict[str, Outcome] = {}
    stopped: str | None = None
    for name, folder in folders.items():
        if stopped:
            done[name] = Failed(f"not run, after {stopped}")
            continue
        try:
            done[name] = await criticise(provider, folder, on_call)
        except ProviderError as exc:
            reason = type(exc).__name__
            done[name] = Failed(reason)
            logger.warning("critic call failed unit=%s error=%s", name, reason)
            if not isinstance(exc, InvalidModelOutput):
                stopped = reason
    return done


def line(finding: Finding) -> str:
    return f"{finding.severity} {finding.rule} {finding.file} {finding.target}: {finding.message}"


def _head(title: str, model: str, calls: int, spend_line: str) -> list[str]:
    return [
        f"# {title}",
        "",
        f"- Model: {model}",
        f"- Prompt: {PROMPT_HASH}",
        f"- Model calls: {calls}",
        f"- {spend_line}",
    ]


def _dropped(outcomes: Sequence[Outcome]) -> list[str]:
    names = [d for o in outcomes if isinstance(o, Reading) for d in o.dropped]
    return [f"- Dropped findings (no such file or target): {len(names)}"] + [
        f"  - {name}" for name in names
    ]


def _listed(name: str, outcome: Outcome) -> list[str]:
    if isinstance(outcome, Failed):
        return [f"- failed {name}: {outcome.reason}"]
    return _bullets(outcome.findings)


def _bullets(findings: Sequence[Finding]) -> list[str]:
    return [f"- {line(f)}" for f in findings] or ["- no findings"]


def folder_report(
    folder: Path,
    rules: Sequence[Finding],
    outcome: Outcome,
    *,
    model: str,
    calls: int,
    spend_line: str,
) -> str:
    text = _head(f"Review of {folder.resolve().name}", model, calls, spend_line) + _dropped(
        [outcome]
    )
    text += ["", "## Rules", *_bullets(rules)]
    text += ["", "## Critic", *_listed(folder.resolve().name, outcome)]
    return "\n".join(text) + "\n"


def faults_report(
    faults: Sequence[Fault],
    changed: Mapping[str, Outcome],
    unchanged: Mapping[str, Outcome],
    rubrics: Mapping[str, int],
    *,
    source: Path,
    model: str,
    calls: int,
    spend_line: str,
) -> str:
    """``changed`` is keyed by fault id, ``unchanged`` and ``rubrics`` by problem folder."""
    outcomes = [*changed.values(), *unchanged.values()]
    failed = sum(isinstance(o, Failed) for o in outcomes)
    results: list[str] = []
    caught = 0
    misnamed = 0
    for fault in faults:
        outcome = changed[fault.id]
        about = f"{fault.id} ({fault.kind}) {fault.problem}/{fault.file} {', '.join(fault.targets)}"
        if isinstance(outcome, Failed):
            results.append(f"- failed {fault.id}: {outcome.reason}")
            continue
        if not any(fault.caught_by(f) for f in outcome.findings):
            misnamed += any(fault.named_by(f) for f in outcome.findings)
            results.append(f"- missed {about}")
        else:
            caught += 1
            base = unchanged[fault.problem]
            also = isinstance(base, Reading) and any(fault.caught_by(f) for f in base.findings)
            note = " (also named on the unchanged folder)" if also else ""
            results.append(f"- caught {about}{note}")
        results += [f"  - {line(f)}" for f in outcome.findings]

    if failed:
        scores = [
            f"- Faults caught: not scored, {failed} of {len(outcomes)} calls failed or did not run"
        ]
    else:
        count = sum(len(o.findings) for o in unchanged.values() if isinstance(o, Reading))
        total = sum(rubrics.values())
        scores = [
            f"- Faults caught: {caught} of {len(faults)}",
            f"- Target named under another rule: {misnamed}",
            f"- Findings on unchanged content: {count} over {total} rubrics "
            f"({count / total:.2f} per rubric)",
        ]

    text = _head("Critic on planted faults", model, calls, spend_line)
    text += [f"- Faults file: {source}", *scores, *_dropped(outcomes), "", "## Faults", *results]
    text += ["", "## Findings on unchanged content"]
    for name, outcome in unchanged.items():
        text += ["", f"### {name} (rubrics: {rubrics[name]})", *_listed(name, outcome)]
    return "\n".join(text) + "\n"
