from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    role: str  # "system", "user", "assistant", "tool_call" or "tool_result"
    text: str
    pinned: bool = False
    call_id: str | None = None  # links a tool_call to its tool_result


def fit_messages(
    messages: list[Message], budget: int, count_tokens: Callable[[str], int]
) -> list[Message]:
    """Return the messages to send, so that their total token count is at most `budget`.

    See the problem statement for the rules.
    """
    ...
