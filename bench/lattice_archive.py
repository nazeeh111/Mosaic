"""Reconstruct earlier unsuccessful proposals as data in the original planner checkout."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from functools import reduce
from operator import or_
from pathlib import Path

from .collective import DATA_ID, METHODS, PATH, base, read, search, unit, write
from .collective_data import inventory
from .collective_runtime import clock, spent
from .evidence import require, sha


def cohorts(row):
    """No successful public inputs or proposals and joint whole-case coverage."""
    target = (1 << row["width"]) - 1
    sets = {}
    for index, group in enumerate(row["pools"]):
        if not isinstance(row["plans"]["compose"][index], list):
            continue
        programs = set(group) - {row["base"]}
        for method in METHODS:
            programs.update(row["plans"][method][index][0])
        masks = [row["values"][i][0] for i in programs]
        if target not in masks and reduce(or_, masks, 0) == target:
            sets[index] = sorted(programs)
    return sets


def materialize(case, row, groups):
    root = base(case)
    programs = {sha(root): root, **{sha(unit(t)): unit(t) for t in case["variants"]}}
    keys = row["keys"]
    values = dict(zip(keys, row["values"], strict=True))
    outcomes = {k: values[k] for k in programs}
    require(sha(root) == keys[row["base"]], "base")

    def observe(text):
        return values[sha(unit(text))]

    for i in groups:
        pool = [keys[j] for j in row["pools"][i]]
        for method in METHODS:
            out = search(
                method,
                sha(root),
                pool,
                programs,
                outcomes,
                row["width"],
                observe,
                1000 * case["n"] + i,
            )
            plan = row["plans"][method][i]
            require(
                out["trials"] == [keys[j] for j in plan[0]] and out["selected"] == keys[plan[1]],
                "changed trial sequence",
            )
    selected = {i for group in groups.values() for i in group}
    sources = {str(i): programs[keys[i]][PATH] for i in sorted(selected)}
    check(row, sources)
    return sources


def check(row, data):
    indices = {str(i) for pool in cohorts(row).values() for i in pool}
    require(data.keys() == indices, "wrong sources")
    require(all(sha(unit(v)) == row["keys"][int(i)] for i, v in data.items()), "different tree")


def run(dest, files):
    start = clock()
    cases, _, _ = inventory()
    require(sha(cases) == DATA_ID, "wrong archive")
    by_id = {c["n"]: c for c in cases}
    dest.mkdir(exist_ok=True, parents=True)
    costs = {}
    counts = Counter()
    for path in files:
        for row in read(path)["cases"]:
            index = row["id"]
            if not (groups := cohorts(row)):
                continue
            t = clock()
            target = dest / f"case-{index}.json.gz"
            if not target.exists():
                text = materialize(by_id[index], row, groups)
                write(target, {"sources": text, "time": spent(t)})
            result = read(target)
            check(row, result["sources"])
            costs[str(index)] = result["time"]
            counts.update(groups=len(groups), programs=len(result["sources"]))
            print(index, len(groups), len(result["sources"]), flush=True)
    summary = {
        "time": spent(start),
        "cases": costs,
        "counts": dict(counts),
        "public": [sha(p.read_bytes()) for p in files],
    }
    summary_path = dest / "costs.json"
    if not summary_path.exists():
        summary_path.write_text(json.dumps(summary, sort_keys=True) + "\n")
    print(summary["counts"], summary["time"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("public", type=Path, nargs=2)
    ns = p.parse_args()
    run(ns.dest, ns.public)
