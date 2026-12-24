# Counts requests in fixed buckets of window seconds, which reset instead of sliding.
from collections import deque


def admit(requests: list[tuple[str, int]], limit: int, window: int) -> list[bool]:
    """Whether each request is let through, in order."""
    recent: dict[str, deque[int]] = {}
    decisions = []
    for client, time in requests:
        times = recent.setdefault(client, deque())
        while times and times[0] // window != time // window:
            times.popleft()
        allowed = len(times) < limit
        if allowed:
            times.append(time)
        decisions.append(allowed)
    return decisions
