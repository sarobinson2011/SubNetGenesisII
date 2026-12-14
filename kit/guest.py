"""Synthetic single-server FIFO. Each call starts with a fresh queue at tick zero."""
from collections import deque


def simulate(state, jobs, boost, mitigation):
    service, pause, extra = state
    queue = deque(range(1, jobs + 1))
    tick = 0
    completions = []
    while queue:
        queue.popleft()
        completed = len(completions)
        if completed > 0 and completed % 2 == 0:
            tick += max(0, pause - mitigation)
        if completed == 4:
            tick += extra
        tick += max(1, service - boost)
        completions.append(tick)
    return completions


def observe(state, probe):
    jobs, deadline = probe
    return simulate(state, jobs, 0, 0)[-1] <= deadline
