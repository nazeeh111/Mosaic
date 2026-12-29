"""Independently reconstruct integrated verdicts, isolated predictions and execution costs."""

from __future__ import annotations

import argparse
import itertools
import json
from collections import Counter
from pathlib import Path

from .evidence import ROOT, require, sha
from .verify_alignment import duration
from .verify_fresh import RESULTS, read_gz

PUBLIC = RESULTS / "factors.json.gz"
TASKS = {
    "14315": ((7, 8), (0, 0, 0, 1, 1), 27),
    "19783": ((6, 7), (1, 0, 0, 0), 19),
    "14248": ((10, 6, 6), (0, 0, 1, 1, 2, 2, 0), 19),
}


def previous(case):
    name = "transfer" if case == "14248" else "production"
    return next(
        r
        for r in map(json.loads, (RESULTS / (name + ".jsonl")).read_bytes().splitlines())
        if r["instance"].endswith("-" + case)
    )


def unpack(case, record):
    shape, groups, overlap = TASKS[case]
    pin = record["pin"]
    rows = record["rows"]
    original = previous(case)
    require(
        pin["case"] == case
        and sha(original) == pin["record"]
        and pin["base"] == original["base"]
        and len(original["pool"]) == 17
        and len(pin["names"]) == len(set(pin["names"]))
        and tuple(pin["groups"]) == groups
        and len(groups) == len(pin["names"])
        and tuple(len(set(c)) for c in pin["columns"]) == shape
        and tuple(map(len, pin["columns"])) == shape,
        "changed axes",
    )
    require(
        pin["inputs"].keys() == {r["tree"] for r in original["pool"].values() if "tree" in r},
        "wrong worker trees",
    )
    require(
        all(sha((ROOT / n).read_bytes()) == h for n, h in pin["drivers"].items()), "driver drift"
    )
    table = {tuple(r["point"]): r for r in rows}
    points = list(itertools.product(*(range(width) for width in shape)))
    require(
        len(rows) == len({r["tree"] for r in rows}) == len(table) == len(points)
        and table.keys() == set(points),
        "incomplete table",
    )
    require(
        table[points[0]]["tree"] == pin["base"]
        and all(table[tuple(v)]["tree"] == k for k, v in pin["inputs"].items()),
        "wrong input mapping",
    )
    seen = {r["tree"]: r for r in original["probes"]}
    repeated = 0
    for r in rows:
        require(
            r["checks"].keys() == set(pin["names"])
            and all(type(b) is bool for b in r["checks"].values())
            and r["bits"] == sum(1 << i for i, n in enumerate(pin["names"]) if r["checks"][n]),
            "wrong individual verdict",
        )
        require(
            "error" not in r
            and all(
                duration(r[k]) and duration(r["charge"][k]) and r["charge"][k] >= r[k]
                for k in ("seconds", "cpu")
            ),
            "incomplete observation",
        )
        if r["tree"] in seen:
            repeated += 1
            earlier = seen[r["tree"]]
            require(
                earlier["bits"] == r["bits"] and earlier["patch"] == r["patch"],
                "earlier observation changed",
            )
    require(repeated == overlap, "incorrect exposure count")
    return pin, table, points


def project(point, axis):
    return tuple(v if j == axis else 0 for j, v in enumerate(point))


def compare(pin, table, points, groups):
    point0 = points[0]
    masks = [sum(1 << i for i, g in enumerate(groups) if g == a) for a in range(len(point0))]
    target = (1 << len(groups)) - 1
    actual = {p for p in points if table[p]["bits"] == target}
    predicted = set()
    mismatch = Counter()
    for p in points:
        inferred = sum(table[project(p, i)]["bits"] & m for i, m in enumerate(masks))
        if inferred == target:
            predicted.add(p)
        changed = inferred ^ table[p]["bits"]
        if changed:
            mismatch["programs"] += 1
            mismatch["answers"] += changed.bit_count()
            mismatch["load_errors"] += int("load" in table[p]["errors"])
            for i, n in enumerate(pin["names"]):
                if changed & (1 << i):
                    mismatch[n] += 1

    def queries(mode, order, first, workers):
        requested = dict.fromkeys([point0, *map(tuple, pin["inputs"].values())] if workers else [])
        if mode in ("project", "verify"):
            for p in points:
                if sum(v != 0 for v in p) <= 1:
                    requested[p] = None
        found = set()
        for p in points:
            if mode == "short":
                for i in order:
                    k = project(p, i)
                    requested[k] = None
                    if table[k]["bits"] & masks[i] != masks[i]:
                        require(p not in predicted, "local failure misclassified")
                        break
                else:
                    require(p in predicted, "unobserved rejection")
            if mode == "project":
                continue
            if mode != "all" and p not in predicted:
                continue
            requested[p] = None
            if p in actual:
                found.add(p)
                if first:
                    break
        expected = actual if mode == "all" else predicted & actual
        if mode != "project":
            require(
                found <= expected
                and (bool(found) == bool(expected) if first else found == expected),
                "missed result",
            )
            require(
                all(p in requested and table[p]["bits"] == target for p in found), "inferred hit"
            )
        cost = Counter()
        for p in requested:
            cost.update(table[p]["charge"])
        return {
            "calls": len(requested),
            **cost,
            "order": list(order),
            "verified": [table[k]["tree"] for k in sorted(found)],
        }

    accounting = {}
    orders = list(itertools.permutations(range(len(masks))))
    for workers in (False, True):
        for first in (False, True):
            key = ("pool+" if workers else "") + ("first" if first else "inventory")
            q = {m: queries(m, [], first, workers) for m in ("all", "project", "verify")}
            for ordering in orders:
                q["short-" + "".join(map(str, ordering))] = queries(
                    "short", ordering, first, workers
                )
            accounting[key] = q
    return {
        "both": len(predicted & actual),
        "false_positive": len(predicted - actual),
        "false_negative": len(actual - predicted),
        "neither": len(points) - len(predicted | actual),
        "mismatch": dict(mismatch),
        "integrated": [table[p]["tree"] for p in sorted(actual)],
        "costs": accounting,
    }


def verify(record):
    require(record.keys() == TASKS.keys(), "different tasks")
    summary = {}
    for case, data in record.items():
        pin, table, points = unpack(case, data)
        result = compare(pin, table, points, pin["groups"])
        result["load_errors"] = sum("load" in r["errors"] for r in table.values())
        if case == "19783":
            result["swapped_dependency"] = compare(pin, table, points, [1, 1, 0, 0])
        summary[case] = result
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    summaries = verify(read_gz(a.public))
    if a.json:
        print(json.dumps(summaries, indent=2))
        return
    for case, item in summaries.items():
        print(
            case,
            {
                k: v
                for k, v in item.items()
                if k not in ("integrated", "costs", "swapped_dependency")
            },
        )
        for row, runs in item["costs"].items():
            best = min((n for n in runs if n.startswith("short")), key=lambda n: runs[n]["calls"])
            print(
                row,
                [
                    (n, runs[n]["calls"], round(runs[n]["seconds"], 2), round(runs[n]["cpu"], 2))
                    for n in ("all", "project", "verify", best)
                ],
            )


if __name__ == "__main__":
    main()
