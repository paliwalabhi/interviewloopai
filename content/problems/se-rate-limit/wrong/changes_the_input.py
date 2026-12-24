# Right answers, but it reverses the caller's list and leaves it reversed.
from collections import deque


def admit(requests: list[tuple[str, int]], limit: int, window: int) -> list[bool]:
    """Whether each request is let through, in order."""
    recent: dict[str, deque[int]] = {}
    decisions = []
    requests.reverse()
    for client, time in reversed(requests):
        times = recent.setdefault(client, deque())
        while times and times[0] <= time - window:
            times.popleft()
        allowed = len(times) < limit
        if allowed:
            times.append(time)
        decisions.append(allowed)
    return decisions
