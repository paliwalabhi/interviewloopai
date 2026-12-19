"""What the model returns for one scoring run, parsed into checked types."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from interviewloop.content_format import Rubric


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Evidence(_Strict):
    """A quote from one event. ``seq`` is the event number in the session log."""

    seq: int = Field(ge=1)
    quote: str


class Present(_Strict):
    answer: Literal["present"]
    evidence: tuple[Evidence, ...] = Field(min_length=1)
    # True when code, not the model, decided the signal. The quote is then a description of
    # the fact, and the quote check skips it. A model reply can never set this.
    computed: bool = False


class Absent(_Strict):
    """The candidate had the chance and did not show it."""

    answer: Literal["absent"]
    reason: str = Field(min_length=1)


class NotAssessed(_Strict):
    """The candidate never had the chance to show it."""

    answer: Literal["not_assessed"]


Finding = Annotated[Present | Absent | NotAssessed, Field(discriminator="answer")]


class Strength(_Strict):
    """Something good the rubric has no signal for. It is shown and never scored."""

    text: str = Field(min_length=1)
    evidence: tuple[Evidence, ...] = Field(min_length=1)


class RunFindings(_Strict):
    signals: dict[str, Finding]
    unscored_strengths: tuple[Strength, ...] = ()


def rubric_mismatches(findings: RunFindings, rubric: Rubric) -> list[str]:
    """List signal ids that are unknown to the rubric or missing from the findings."""
    known = {s.id for s in rubric.signals}
    problems = [
        f"signal '{sid}' is unknown to the rubric" for sid in findings.signals if sid not in known
    ]
    problems += [
        f"signal '{s.id}' is missing from the findings"
        for s in rubric.signals
        if s.id not in findings.signals
    ]
    return problems
