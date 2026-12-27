"""Exact empirical choices for up to two attempts, including a retry.

A trial cannot be its own fallback. On one task with n archived attempts
from the same agent, the expected utility of the next attempt after a
particular failure j is (sum(utility) - utility[j]) / (n - 1). An attempt
from a different agent can use all that agent's results on the task.
Average per task first so a heavily sampled task cannot dominate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import median


def money(value):
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        raise ValueError("expected finite nonnegative cost")
    return value


@dataclass(frozen=True)
class Trial:
    passed: bool
    usd: float
    seconds: float

    def __post_init__(self):
        if type(self.passed) is not bool:
            raise ValueError("a trial needs a boolean result")
        money(self.usd)
        money(self.seconds)


@dataclass(frozen=True)
class Plan:
    first: str | None
    second: str | None = None
    threshold: float | None = None
    quick: str | None = None
    slow: str | None = None

    def after_failure(self, seconds):
        if self.threshold is None or seconds is None:
            return self.second
        return self.quick if money(seconds) <= self.threshold else self.slow


def plan(history, agents, *, loss_usd, second_usd=0.0, limits=None, reserve=None, remaining=None):
    """Fit a fixed, switch-only and duration-conditioned plan to a common panel.

    Each row maps every agent to a list of Trial objects. This assumes fresh
    attempts under comparable conditions. Sequential follow-ups on a prior
    worker's edits violate this assumption.
    """
    loss, rate = money(loss_usd), money(second_usd)
    names = sorted(set(agents))
    if not names or len(names) > 64 or not all(isinstance(k, str) and k.strip() for k in names):
        raise ValueError("expected 1-64 named agents")
    if limits is not None and any(type(limits[n]) is not int or limits[n] < 1 for n in names):
        raise ValueError("all agents need positive attempt limits")
    if remaining is not None and reserve is None:
        raise ValueError("a spending limit requires an explicit reservation per agent")
    cap = float("inf") if remaining is None else money(remaining)
    price = {a: money(reserve[a]) if reserve is not None else 0.0 for a in names}
    rows = [r for r in history if all(r.get(a) for a in names)]
    if not rows:
        raise ValueError("no complete history shared by these agents")
    # First compute the unconditional gains and retain the contribution
    # of each individual failure, needed for a same-agent retry.
    rewards = []
    failures = {a: [] for a in names}
    for i, row in enumerate(rows):
        means = {}
        for a in names:
            trials = row[a]
            values = [loss * t.passed - t.usd - rate * t.seconds for t in trials]
            means[a] = sum(values) / len(values)
            for t, v in zip(trials, values, strict=True):
                if not t.passed:
                    failures[a].append((i, t.seconds, v, len(values)))
        rewards.append(means)

    def allowed(a, b):
        if price[a] + price[b] > cap + 1e-9:
            return False
        return a != b or ((limits is None or limits[a] >= 2) and all(len(r[a]) >= 2 for r in rows))

    def gains(a, b):
        for i, t, u, n in failures[a]:
            mean = rewards[i][b]
            second = (n * mean - u) / (n - 1) if b == a else mean
            yield t, second / n, 1 / n

    count = len(rewards)
    options = {(): 0.0}
    for a in names:
        if price[a] > cap + 1e-9:
            continue
        options[a,] = sum(row[a] for row in rewards) / count
        for b in names:
            if allowed(a, b):
                options[a, b] = options[a,] + sum(g for _, g, _ in gains(a, b)) / count

    def choose(orders):
        order = min(orders, key=lambda seq: (-round(options[seq], 12), len(seq), seq))
        return Plan(*(order or (None,)))

    fixed = choose(options)
    switch = choose(seq for seq in options if len(set(seq)) == len(seq))
    conditional = fixed
    a = fixed.first
    if a and failures[a]:
        cut = median(t for _, t, _, _ in failures[a])
        choices = [{None: 0.0}, {None: 0.0}]
        for b in names:
            if not allowed(a, b):
                continue
            total = mass = 0.0
            buckets = [[0.0, 0.0], [0.0, 0.0]]
            for t, g, w in gains(a, b):
                total += g
                mass += w
                bucket = buckets[int(t > cut)]
                bucket[0] += g
                bucket[1] += w
            for j, (amount, weight) in enumerate(buckets):
                choices[j][b] = (amount + 8 * total / mass) / (weight + 8)
        # Dict order puts stopping first, followed by lexical order.
        quick, slow = [max(c, key=lambda k, c=c: round(c[k], 12)) for c in choices]
        conditional = Plan(a, fixed.second, cut, quick, slow)
    return {"fixed": fixed, "switch": switch, "duration": conditional}
