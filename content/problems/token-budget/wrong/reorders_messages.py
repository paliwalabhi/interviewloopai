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
    costs = [count_tokens(m.text) for m in messages]
    user_positions = [i for i, m in enumerate(messages) if m.role == "user"]
    last_user = user_positions[-1] if user_positions else None

    # A tool call and its result share a group, and a group is kept or dropped as one.
    groups: list[list[int]] = []
    by_call: dict[str, list[int]] = {}
    for i, m in enumerate(messages):
        if m.call_id is None:
            groups.append([i])
        elif m.call_id in by_call:
            by_call[m.call_id].append(i)
        else:
            by_call[m.call_id] = [i]
            groups.append(by_call[m.call_id])

    total = sum(costs)
    kept = set(range(len(messages)))
    for group in groups:  # oldest group first
        if total <= budget:
            break
        if any(messages[i].pinned or i == last_user for i in group):
            continue
        total -= sum(costs[i] for i in group)
        kept -= set(group)
    if total > budget:
        raise ValueError("pinned messages and the last user message do not fit the budget")
    pinned = [m for i, m in enumerate(messages) if i in kept and m.pinned]
    rest = [m for i, m in enumerate(messages) if i in kept and not m.pinned]
    return pinned + rest
