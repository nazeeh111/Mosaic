"""Measure selection from a local anonymous batch. Recheck every timed choice."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from ..evidence import require, sha
from ..verify_fresh import read_gz
from .incidence import FROZEN, index
from .select import BATCHES, RESULTS, changes, primary


def clock():
    return time.perf_counter(), time.process_time()


def spent(start):
    return [round(a - b, 6) for a, b in zip(clock(), start, strict=True)]


def measure(root, panel):
    sealed = read_gz(RESULTS / ("variance-" + panel + ".json.gz"))
    require(sha(sealed) == FROZEN[panel], "plan")
    start = clock()
    batch = read_gz(root / (panel + "-blind.json.gz"))
    groups = {x["key"]: x for x in batch}
    by_issue = index(groups)
    parsed = spent(start)
    order = {}
    costs = []
    for keys in by_issue.values():
        now = clock()
        features = {k: [changes(p)[0] for p in groups[k]["patches"]] for k in keys}
        for key in keys:
            peers = [a for k in keys if k != key for a in features[k]]
            order[key] = primary(features[key], peers)[0]
        costs.append(spent(now))
    elapsed = spent(start)
    require(
        sha(batch) == BATCHES[panel]
        and order == {k: g["orders"]["peer"] for k, g in sealed["rows"].items()},
        "different choices",
    )
    return {"total": elapsed, "load": parsed, "issues": costs, "choices": sha(order)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    args = p.parse_args()
    for panel in BATCHES:
        print(json.dumps({"batch": panel, **measure(args.root, panel)}, sort_keys=True), flush=True)
