"""Replay the patch budget comparison without source code or repository access."""

from __future__ import annotations

import gzip
import itertools
import json
import operator
import time
from collections import Counter
from fractions import Fraction
from functools import reduce
from pathlib import Path

from mosaic.demonstrations import choose
from mosaic.workspace import digest

HERE = Path(__file__).parent
INPUT = HERE / "results/example-patches-inputs.json"
DATA = HERE / "results/example-patches.json.gz"
PINS = json.loads(INPUT.read_bytes())


def union(values):
    return reduce(operator.or_, values, 0)


def score(options, keys):
    gains = union(options[k][0] for k in keys)
    size = sum(options[k][1] for k in keys)
    lost = sum(options[k][2] for k in keys)
    return -gains.bit_count(), size, lost, len(keys), tuple(sorted(keys))


def oracle(options, limit):
    """Enumerate every subset of distinct gain sets, at most 256 in this panel."""
    # Two examples with identical gains cannot both be needed.
    groups = {}
    for key, (gain, size, loss) in options.items():
        if size <= limit:
            groups.setdefault(gain, []).append((size, loss, key))
    reps = [min(group)[2] for group in groups.values()]
    scores = (
        score(options, keys)
        for n in range(len(reps) + 1)
        for keys in itertools.combinations(reps, n)
    )
    return min(s for s in scores if s[1] <= limit)[-1]


def greedy(options, limit, ratio):
    keys = []
    seen = 0
    while True:
        fits = []
        for key, (gain, size, loss) in options.items():
            new = (gain & ~seen).bit_count()
            if new and size <= limit:
                fits.append((-Fraction(new, size) if ratio else 0, -new, size, loss, key))
        if not fits:
            return keys
        key = min(fits)[-1]
        keys.append(key)
        seen |= options[key][0]
        limit -= options[key][1]


def current(options, limit, order):
    keys = []
    for key in order:
        if options[key][1] <= limit:
            keys.append(key)
            limit -= options[key][1]
    return keys


def compare(cases):
    totals = Counter()
    rows = {}
    runtime = Counter()
    for case in cases.values():
        options = {k: tuple(v[:3]) for k, v in case["options"].items()}
        available = union(gain for gain, *_ in options.values())
        missing = case["missing"]
        order = case["current"]
        if (
            not missing
            or available & ~missing
            or union(options[k][0] for k in order) != available
            or any(not gain or size <= 0 or loss < 0 for gain, size, loss in options.values())
        ):
            raise ValueError("invalid program table")
        totals.update(
            misses=1,
            missing=missing.bit_count(),
            available=available.bit_count(),
            useful=bool(options),
            candidates=len(options),
        )
        for budget in PINS["budgets"]:
            limit = sum(v[1] for v in options.values()) if budget is None else budget
            targets = rows.setdefault(str(budget or "all"), {})
            oracle_ids = oracle(options, limit)
            for method in ("current", "greedy", "ratio", "exact"):
                start = time.process_time_ns()
                if method == "current":
                    ids = current(options, limit, order)
                elif method == "exact":
                    ids, proved = choose(options, limit)
                    if not proved or ids != oracle_ids:
                        raise ValueError("selector disagrees with enumeration")
                else:
                    ids = greedy(options, limit, method == "ratio")
                runtime[method] += time.process_time_ns() - start
                negative, size, loss, count, _ = score(options, ids)
                if size > limit or len(set(ids)) != count:
                    raise ValueError("invalid selection")
                targets.setdefault(method, Counter()).update(
                    covered=-negative,
                    bytes=size,
                    lost=loss,
                    patches=count,
                    full=bool(available) and -negative == available.bit_count(),
                    different=tuple(sorted(ids)) != oracle_ids,
                )
    return {"totals": totals, "budgets": rows, "selection_cpu_ns": runtime}


def load():
    data = json.loads(gzip.decompress(DATA.read_bytes()))
    if data["input"] != digest(INPUT.read_bytes()):
        raise ValueError("changed study inputs")
    for panel in ("archive", "field"):
        if set(data[panel]) != set(PINS[panel]):
            raise ValueError("changed reports")
    return data


if __name__ == "__main__":
    data = load()
    print(
        json.dumps(
            {key: compare(data[key]) for key in ("archive", "field", "controlled")}, indent=2
        )
    )
