"""Exhaust all three-plus-two allocations for each unordered pair of configurations."""

from __future__ import annotations

import itertools
import json
import math
from collections import Counter
from statistics import fmean

from ..evidence import require
from .incidence import blocks, index, mask
from .verify import GRADES, interval, load, outcomes

NAMES = ("peer", "pooled", "size", "oracle")


def projected(hist, group):
    """Merge histogram entries indistinguishable when only two groups are available."""
    active = mask(group)
    counts = Counter()
    for bits, count in hist:
        if bits & active:
            counts[bits & active] += count
    return {j: [(m, n) for m, n in counts.items() if m & (1 << j)] for j in group}


def allocation(hist, hashes, truth, a, b):
    """Each set contains unique shown candidates in that configuration."""
    if not a and not b:
        return (0,) * 4
    ranks = {}
    for mine, other in ((a, b), (b, a)):
        peer = mask(other)
        own = mask(mine)
        both = peer | own
        for j in mine:
            overlap = within = pooled = size = 0
            for bits, n in hist[j]:
                overlap += n * bool(bits & peer)
                within += n * ((bits & own).bit_count() - 1)
                pooled += n * ((bits & both).bit_count() - 1)
                size += n
            ranks[j] = ((-overlap, -within), -pooled, -size)
    results = [truth[min(ranks, key=lambda j: (ranks[j][i], hashes[j]))] for i in range(3)]
    return (*results, max(truth[j] for j in ranks))


def choices(runs, part, n):
    positions = [None if t[0] is None else part[t[0]] for t in runs]
    return Counter(
        frozenset(p for p in s if p is not None) for s in itertools.combinations(positions, n)
    )


def pair(hist, parts, grades, truth, hashes, x, y):
    subset = projected(hist, [*parts[x], *parts[y]])

    def experiment(k):
        xs = choices(grades[x]["runs"], parts[x], k)
        ys = choices(grades[y]["runs"], parts[y], 5 - k)
        totals = [0] * 4
        n = 0
        for (a, left), (b, right) in itertools.product(xs.items(), ys.items()):
            weight = left * right
            n += weight
            results = allocation(subset, hashes, truth, a, b)
            for j, v in enumerate(results):
                totals[j] += v * weight
        require(n == math.comb(5, k) ** 2, "incorrect multiplicity")
        return [v / n for v in totals]

    def mean(k):
        return [(a + b) / 2 for a, b in zip(experiment(k), experiment(5 - k), strict=True)]

    return [*mean(5), *mean(3)]


def evaluate(panel):
    rows, matrix, grade = load(panel)
    data = grade["rows"]
    issues = []
    count = 0
    for task, keys in index(rows).items():
        if len(keys) < 2:
            continue
        parts = blocks(keys, rows)
        candidates = [(h, k) for k in keys for h in rows[k]["patches"]]
        truth = [v for k in keys for v in outcomes(rows[k], data[k])]
        comparisons = []
        for x, y in itertools.combinations(keys, 2):
            r = pair(matrix[task], parts, data, truth, candidates, x, y)
            for i, name in enumerate(("own", "own", "size")):
                same = fmean(truth[parts[k][rows[k]["orders"][name][0]]] for k in (x, y))
                require(same == r[i], "five-retry control")
            comparisons.append(r)
        count += len(comparisons)
        issues.append((task, [fmean(v) for v in zip(*comparisons, strict=True)]))
    vals = [v for t, v in sorted(issues)]
    delta = [(r[4] - r[0], 1) for r in vals]
    return {
        "issues": len(issues),
        "pairs": count,
        "mixtures": count * 200,
        "percent": {
            setting: {
                name: round(100 * fmean(r[off + j] for r in vals), 4)
                for j, name in enumerate(NAMES)
            }
            for setting, off in (("five", 0), ("three_two", 4))
        },
        "delta_peer_pp": round(100 * fmean(x for x, _ in delta), 4),
        "interval_peer_pp": interval(delta),
    }


if __name__ == "__main__":
    for panel in GRADES:
        print(panel, json.dumps(evaluate(panel), sort_keys=True), flush=True)
