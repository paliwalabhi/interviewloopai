# Shares one count between all clients.
from collections import deque


def admit(requests: list[tuple[str, int]], limit: int, window: int) -> list[bool]:
    """Whether each request is let through, in order."""
    recent: dict[str, deque[int]] = {}
    decisions = []
    for _client, time in requests:
        times = recent.setdefault("all", deque())
        while times and times[0] <= time - window:
            times.popleft()
        allowed = len(times) < limit
        if allowed:
            times.append(time)
        decisions.append(allowed)
    return decisions
