"""Regenerate every public proposal before grading only the frozen nominations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .collective import METHODS, PATH, episode, load_panel, read, write
from .collective_pack import compact
from .collective_runtime import build, clock, spent
from .evidence import require, sha


def rebuild(case, record):
    """The decision procedure can see only the observations in the public table."""
    index = dict(zip(record["keys"], record["values"], strict=True))

    def lookup(text):
        return index[sha({PATH: text})]

    rows = {}
    sources = {}
    for method in METHODS:
        rows[method], programs = episode(case, method, lookup)
        sources.update(programs)
    replay = compact(rows)
    for field in ("id", "base", "width", "keys", "values", "inputs", "pools"):
        require(replay[field] == record[field], f"replay of {field}")
    for name in METHODS:
        for plan, saved in zip(replay["plans"][name], record["plans"][name], strict=True):
            if isinstance(plan, list):
                require(plan[:-1] == saved[:-1], f"changed decision for {name}")
            else:
                require(plan == saved, "changed eligibility")
    require(sources.keys() == index.keys(), "unreconstructed programs")
    return [sources[k][PATH] for k in record["keys"]]


def nominees(record):
    target = (1 << record["width"]) - 1
    pool = {record["base"], *[i for i, _ in record["inputs"]]}
    return sorted(
        pool
        | {
            q[1]
            for plans in record["plans"].values()
            for q in plans
            if isinstance(q, list) and record["values"][q[1]][0] == target
        }
    )


def grade(case, record, runtime):
    begin = clock()
    sources = rebuild(case, record)
    rebuild_time = spent(begin)
    chosen = nominees(record)
    results = []
    checks = case["public"] + case["gate"]
    for _ in range(2):
        with runtime.session("collective_judge.py") as (setup, submit):
            setup({**case, "tests": checks}, "tests")
            results.append([submit(sources[i]) for i in chosen])
    return {
        "id": case["n"],
        "hidden": len(case["gate"]),
        "ids": chosen,
        "checks": results,
        "reconstruction": rebuild_time,
        "time": spent(begin),
    }


def run(public, dest):
    start = clock()
    record = read(public)
    cases, _, blob = load_panel(record["panel"]["phase"])
    result = {"public": sha(public.read_bytes()), "cases": []}
    with build(blob) as runtime:
        require(runtime.version == record["panel"]["runtime"], "guest engine changed")
        result["setup"] = spent(start)
        for case, r in zip(cases, record["cases"], strict=True):
            require(case["n"] == r["id"], "task order changed")
            row = grade(case, r, runtime)
            result["cases"].append(row)
            print(row["id"], len(row["ids"]), row["time"], flush=True)
    result["total"] = spent(start)
    write(dest, result)
    print(json.dumps(result["total"]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("public", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    require(not args.dest.exists(), "choose a new output path")
    run(args.public, args.dest)
