"""Development study on the completely unsuccessful pools in the original archive."""

from __future__ import annotations

import argparse
from pathlib import Path

from .collective import DATA_ID, unit
from .collective_data import inventory, normalized
from .collective_runtime import build, clock, spent
from .evidence import ROOT, require, sha
from .loop_rules import rules
from .verify_fresh import RESULTS, read_gz, write

METHODS = ("lift", "splice", "retime", "tune", "combine")
PUBLIC = RESULTS / "loop-search.json.gz"
GRADE = RESULTS / "loop-grade.json.gz"
CAP = 8
PINS = {
    "development": "65b8e41062ed8f7296b0fc143e0ac33d0fa050d5bb79d282558b4e3f33ab6c57",
    "transfer": "8d17538c0d6cd0fb5f7d3c1cc52fdebb7e48afbac701faba48572d85b0aa0f07",
}


def pools():
    for part, pin in PINS.items():
        archive = read_gz(RESULTS / f"collective-{part}-public.json.gz")
        require(sha(archive) == pin, "changed archive")
        for row in archive["cases"]:
            if all(row["values"][i][0] != (1 << row["width"]) - 1 for i, _ in row["inputs"]):
                yield row


def proposals(row, case, method):
    sources = {sha(unit(src)): src for src in case["variants"]}
    observations = {row["keys"][i]: row["values"][i][0] for i, _ in row["inputs"]}
    require(sources.keys() == observations.keys() and len(case["public"]) == row["width"], "roster")
    keys = sorted(sources, key=lambda k: (-observations[k].bit_count(), len(sources[k]), k))
    seen = set(keys)
    for site, text in rules(method, [(k, sources[k]) for k in keys]):
        if text is None:
            continue
        code = normalized(text, case["fn"])
        require(code and code[0] == case["args"], "generated outside the study language")
        key = sha(unit(code[1]))
        if key in seen:
            continue
        seen.add(key)
        yield site, key, code[1]


def run(case, row, submit):
    """Share identical deterministic observations. Never transfer votes between policies."""
    values = {}
    plans = {}
    bodies = {}
    for method in METHODS:
        start = clock()
        ids = []
        winner = None
        for site, key, src in proposals(row, case, method):
            if key not in values:
                before = clock()
                verdict = submit(src)
                values[key] = {"answer": verdict, "cost": spent(before)}
            bodies[key] = src
            ids.append([site, key])
            if values[key]["answer"][0] == (1 << row["width"]) - 1:
                winner = key
                break
            if len(ids) >= CAP:
                break
        plans[method] = {"proposals": ids, "winner": winner, "time": spent(start)}
    return {"plans": plans, "values": values}, bodies


def search(case, row, runtime):
    with runtime.session() as (setup, submit):
        setup(case)
        return run(case, row, submit)[0]


def grade(case, row, runtime, frozen):
    def lookup(text):
        return frozen["values"][sha(unit(text))]["answer"]

    replay, bodies = run(case, row, lookup)
    for name, method in replay["plans"].items():
        for k in ("proposals", "winner"):
            require(method[k] == frozen["plans"][name][k], "decision changed")
    require(set(bodies) == frozen["values"].keys(), "different queries")
    # Retain all tested controls here too. The gate never revises a nomination.
    keys = sorted(bodies)
    checks = []
    for pass_number in (0, 1):
        values = {}
        if keys:
            with runtime.session() as (setup, submit):
                setup({**case, "public": case["public"] + case["gate"]})
                for key in keys if not pass_number else keys[::-1]:
                    values[key] = submit(bodies[key])
        checks.append(values)
    return {"checks": checks, "extra": len(case["gate"])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["search", "grade"])
    p.add_argument("dest", type=Path)
    p.add_argument("--public", type=Path, default=PUBLIC)
    a = p.parse_args()
    require(not a.dest.exists(), "record already exists")
    start = clock()
    prior = read_gz(a.public) if a.stage == "grade" else None
    cases, _, blob = inventory()
    require(sha(cases) == DATA_ID, "roster changed")
    programs = {x["n"]: x for x in cases}
    files = {
        f: sha((ROOT / f).read_bytes())
        for f in (
            "loop_rules.py",
            "loop_repair.py",
            "collective_data.py",
            "collective_runtime.py",
            "collective_guest.py",
        )
    }
    rows = {}
    with build(blob) as runtime:
        pin = {
            "files": files,
            "data": DATA_ID,
            "runtime": runtime.version,
            "stdlib": runtime.identity,
            "budget": CAP,
        }
        if prior is not None:
            require(prior["pin"] == pin, "changed runtime")
        setup = spent(start)
        print("ready", setup, flush=True)
        for r in pools():
            n = str(r["id"])
            case = programs[r["id"]]
            begin = clock()
            if prior is None:
                row = search(case, r, runtime)
                print(
                    n,
                    [
                        (m, len(v["proposals"]), bool(v["winner"]))
                        for m, v in row["plans"].items()
                        if v["proposals"]
                    ],
                    flush=True,
                )
            else:
                row = grade(case, r, runtime, prior["rows"][n])
                print(n, len(row["checks"][0]), flush=True)
            rows[n] = {**row, "time": spent(begin)}
    data = {
        "pin": pin,
        "public": sha(prior) if prior else None,
        "setup": setup,
        "rows": rows,
        "total": spent(start),
    }
    write(a.dest, data)
    print(sha(data), data["total"])


if __name__ == "__main__":
    main()
