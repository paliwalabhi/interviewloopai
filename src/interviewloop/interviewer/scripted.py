"""A scripted interviewer for tests and demos. It answers from a list."""

from collections.abc import AsyncIterator, Sequence

from interviewloop.interviewer.types import Delta, ReplyPart, Said, TurnContext


class ScriptedInterviewer:
    """Answers each candidate turn from a script. A string is a reply; a list is parts.

    After the script runs out it keeps saying "Go on."
    """

    def __init__(self, turns: Sequence[str | Sequence[ReplyPart]] = ()) -> None:
        self._turns = list(turns)
        self._next = 0

    async def reply(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        item: str | Sequence[ReplyPart] = (
            self._turns[self._next] if self._next < len(self._turns) else "Go on."
        )
        self._next += 1
        parts: Sequence[ReplyPart]
        if isinstance(item, str):
            words = item.split(" ")
            parts = [
                *([Delta(w + " ") for w in words] if ctx.mode == "streamed" else []),
                Said(item),
            ]
        else:
            parts = item
        for part in parts:
            yield part

    async def nudge(self, ctx: TurnContext) -> AsyncIterator[ReplyPart]:
        return
        yield  # pragma: no cover
