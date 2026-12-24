"""Generate a weak, mid and strong planted session for one rubric, and label them blind."""

import json
import logging
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path

from interviewloop.checks.planted import mean_level
from interviewloop.content_format import Problem, Rubric
from interviewloop.evaluator.facts import Facts, compute_facts
from interviewloop.evaluator.findings import Finding, RunFindings
from interviewloop.evaluator.levels import score_run
from interviewloop.evaluator.prompt import prompt_hash
from interviewloop.events import Event, NewEvent, SessionMeta
from interviewloop.models.base import Completion, ModelRequest, Provider, ProviderError, T
from interviewloop.review.labels import Unlabelled, blind_label, decide
from interviewloop.review.plans import TIERS, Answer, SessionPlan, session_plan
from interviewloop.review.writer import PROMPT_HASH, DraftError, write_session

logger = logging.getLogger(__name__)

ROUNDS = ("case", "behavioural")
# A fixed start, so that the same replies give the same files.
STARTED_AT = "2026-01-01T00:00:00Z"


class Counted:
    """A provider that says when it is about to be called."""

    def __init__(self, inner: Provider, on_call: Callable[[], None]) -> None:
        self._inner = inner
        self._on_call = on_call

    @property
    def spec(self) -> str:
        return self._inner.spec

    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]:
        self._on_call()
        return await self._inner.complete_json(request, schema)

    async def stream_text(self, request: ModelRequest) -> AsyncIterator[str]:
        self._on_call()
        async for part in self._inner.stream_text(request):
            yield part


@dataclass(frozen=True)
class Dispute:
    """A signal the verifier answered unlike the plan."""

    signal: str
    planned: Answer
    verifier: Answer
    third: Answer
    # None when no two of the three are alike.
    decided: Finding | None

    def line(self, session: str) -> str:
        text = (
            f"- {session} {self.signal}: planned {self.planned}, verifier {self.verifier}, "
            f"third {self.third}"
        )
        return text if self.decided is None else f"{text} -> {self.decided.answer}"


@dataclass(frozen=True)
class Session:
    name: str
    plan: SessionPlan
    meta: SessionMeta
    events: list[NewEvent]
    # None until labelled, and when a signal is undecided.
    labels: RunFindings | None = None
    facts: Facts | None = None
    disputes: tuple[Dispute, ...] = ()

    def file(self) -> str:
        data = {
            "meta": self.meta.model_dump(mode="json", exclude_defaults=True)
            | {"job_level": self.meta.job_level},
            "events": [e.model_dump(mode="json", exclude_none=True) for e in self.events],
        }
        return json.dumps(data, indent=1) + "\n"


@dataclass(frozen=True)
class Generated:
    sessions: tuple[Session, ...]
    # Why the run stopped early, or None.
    failure: str | None = None

    @property
    def flagged(self) -> list[str]:
        return [d.line(s.name) for s in self.sessions for d in s.disputes if d.decided is None]

    @property
    def blocked(self) -> bool:
        return self.failure is not None or bool(self.flagged)


async def _label(
    session: Session, rubric: Rubric, facts: Facts, verifier: Provider, third: Provider
) -> Session | Unlabelled:
    events = [Event(seq=i, event=e) for i, e in enumerate(session.events, start=1)]
    first = await blind_label(verifier, rubric, events, facts)
    if isinstance(first, Unlabelled):
        return first
    disputed = [
        sid for sid, planned in session.plan.answers.items() if first.signals[sid].answer != planned
    ]
    signals = dict(first.signals)
    disputes: list[Dispute] = []
    if disputed:
        other = await blind_label(third, rubric, events, facts)
        if isinstance(other, Unlabelled):
            return other
        for sid in disputed:
            planned = session.plan.answers[sid]
            mine, theirs = first.signals[sid], other.signals[sid]
            decided = decide(planned, mine, theirs)
            disputes.append(Dispute(sid, planned, mine.answer, theirs.answer, decided))
            if decided is not None:
                signals[sid] = decided
    undecided = any(d.decided is None for d in disputes)
    return Session(
        session.name,
        session.plan,
        session.meta,
        session.events,
        labels=None if undecided else RunFindings(signals=signals),
        facts=facts,
        disputes=tuple(disputes),
    )


async def generate(
    problem: Problem, rubric: Rubric, *, writer: Provider, verifier: Provider, third: Provider
) -> Generated:
    """Stops at the first session that cannot be written or labelled, so no more is paid for a set
    that cannot be kept. An undecided signal does not stop it, so that all are listed."""
    done: list[Session] = []
    for tier in TIERS:
        name = f"{problem.id}-{rubric.job_level}-{tier}"
        plan = session_plan(problem, rubric, tier)
        meta = SessionMeta.model_validate(
            {
                "problem_id": problem.id,
                "interview_type": problem.interview_type,
                "started_at": STARTED_AT,
                "job_level": rubric.job_level,
            }
        )
        try:
            session = Session(name, plan, meta, await write_session(writer, problem, rubric, plan))
            done.append(session)
            events = [Event(seq=i, event=e) for i, e in enumerate(session.events, start=1)]
            labelled = await _label(
                session, rubric, compute_facts(events, problem), verifier, third
            )
        except (DraftError, ProviderError) as exc:
            reason = str(exc) if isinstance(exc, DraftError) else type(exc).__name__
            logger.warning("generation stopped session=%s error=%s", name, type(exc).__name__)
            return Generated(tuple(done), f"{name}: {reason}")
        if isinstance(labelled, Unlabelled):
            logger.warning("generation stopped session=%s error=unlabelled", name)
            return Generated(tuple(done), f"{name}: {'; '.join(labelled.reasons)}")
        done[-1] = labelled
    return Generated(tuple(done))


def write_sessions(folder: Path, generated: Generated) -> None:
    (folder / "sessions").mkdir(parents=True, exist_ok=True)
    for session in generated.sessions:
        (folder / "sessions" / f"{session.name}.json").write_text(session.file(), encoding="utf-8")


def write_set(folder: Path, generated: Generated) -> None:
    """The fixture layout that ``interviewloop check --fixtures`` loads. Only for a set that is not
    blocked. Other sets already in the folder are kept."""
    write_sessions(folder, generated)
    (folder / "labels").mkdir(exist_ok=True)
    deletable_file = folder / "deletable.json"
    deletable: dict[str, list[str]] = {}
    if deletable_file.is_file():
        deletable = json.loads(deletable_file.read_text(encoding="utf-8"))
    for session in generated.sessions:
        if session.labels is None:
            raise ValueError(f"{session.name} has no labels")
        labels = session.labels.model_dump(mode="json", exclude_defaults=True)
        (folder / "labels" / f"{session.name}.json").write_text(
            json.dumps(labels, indent=1) + "\n", encoding="utf-8"
        )
        # Nobody has shown that any signal rests on one turn alone, so none is deletable.
        deletable[session.name] = []
    deletable_file.write_text(json.dumps(deletable, indent=1) + "\n", encoding="utf-8")


def _ranking(generated: Generated, rubric: Rubric) -> str:
    means: list[float] = []
    for session in generated.sessions:
        if session.labels is None or session.facts is None:
            raise ValueError(f"{session.name} has no labels")
        result = score_run(rubric, session.labels, session.facts)
        means.append(mean_level({d.dimension_id: d.level for d in result.dimensions}))
    rising = all(a < b for a, b in zip(means, means[1:], strict=False))
    listed = ", ".join(f"{m:.2f}" for m in means)
    return f"Mean levels {listed}, ranking weak < mid < strong: {'correct' if rising else 'wrong'}"


def generated_report(
    generated: Generated,
    rubric: Rubric,
    *,
    models: dict[str, str],
    calls: int,
    spend_line: str,
    written: Path,
) -> str:
    text = [f"# Generated sessions for {rubric.id} version {rubric.version}", ""]
    text += [f"- {role}: {spec}" for role, spec in models.items()]
    text += [
        f"- Writer prompt: {PROMPT_HASH}",
        f"- Labeller prompt: {prompt_hash(rubric)[:12]}",
        f"- Model calls: {calls}",
        f"- {spend_line}",
        "",
    ]
    disputes = [d.line(s.name) for s in generated.sessions for d in s.disputes]
    reached = sum(
        a != "not_assessed"
        for s in generated.sessions
        if s.facts is not None
        for a in s.plan.answers.values()
    )
    text += [f"- {s.name}: {len(s.events)} events" for s in generated.sessions]
    share = f" ({len(disputes) / reached:.0%})" if reached else ""
    text.append(f"- Signals that needed the third model: {len(disputes)} of {reached}{share}")
    text += [f"  {d}" for d in disputes]
    if generated.failure is not None:
        text.append(f"- Failed: {generated.failure}")
    elif generated.flagged:
        text += ["- Flagged signals, for rewriting:", *[f"  {f}" for f in generated.flagged]]
    else:
        text.append("- Flagged signals: none")
    if generated.blocked:
        text.append(f"- The set is blocked. Nothing was written to {written}.")
    else:
        text += [f"- {_ranking(generated, rubric)}", f"- Written to {written}."]
    return "\n".join(text) + "\n"
