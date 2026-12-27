"""Paired archive replay. Compare 17 to 30 sources on the same eight issues."""

from __future__ import annotations

import argparse
import concurrent.futures
import time
from pathlib import Path

from mosaic.workspace import digest

from .evidence import historical_row, read, save
from .native import HERE, checkout
from .sources import (
    DATA,
    EXPANSION,
    build_pool,
    candidates,
    manifest,
    prepare,
    read_predictions,
)
from .study import Measurements, atomic, patch

GROUPS = {
    "early": ["adaptive"],
    "expanded": [
        "adaptive",
        "paired",
        "additive",
        "greedy",
        "whole",
        "random",
        "frozen",
        "consensus",
        "evolve",
    ],
}
SEED, CAP = 378, 12


def identity(case, sources, methods):
    return {
        "case": case,
        "task": manifest(expanded=True)["tasks"][case],
        "submissions": sources,
        "engine": {
            p.name: digest(p.read_bytes()) for p in sorted((HERE.parent / "mosaic").glob("*.py"))
        },
        "runner": {
            name: digest((HERE / f"{name}.py").read_bytes())
            for name in (
                "probes",
                "expansion_checks",
                "native",
                "oracle",
                "sources",
                "study",
                "expand",
            )
        },
        "methods": methods,
        "budget": CAP,
        "seed": SEED,
        "reduce": True,
    }


def pin(path, value):
    if path.is_file():
        if read(path) != value:
            raise ValueError(f"study changed at {path}, use a new output directory")
    else:
        atomic(path, value)


def replay(case, pool, folder):
    """Cache executions across groups but reconstruct independent policy costs."""
    started = time.perf_counter()
    folder.mkdir(parents=True, exist_ok=True)
    lock = manifest(expanded=True)
    prepare(lock, case)
    sources = {"early": manifest()["submissions"], "expanded": lock["submissions"]}
    control = read(DATA / "controls" / f"{case}.json")
    for group, methods in GROUPS.items():
        (folder / group).mkdir(exist_ok=True)
        pin(folder / group / "identity.json", identity(case, sources[group], methods))
    if (folder / "complete.json").is_file():
        # Validate the stored decisions and tree measurements before skipping.
        summary(folder, control)
        print(case, "already complete", flush=True)
        return
    measures = Measurements(case, folder)
    outcomes = {}
    with checkout(case, tests=False) as root:
        measures.base, full = build_pool(case, root, pool)
        pin(folder / "pool.json", pool)
        if not full or not control["eligible"]:
            reason = "no_inputs" if not full else "calibration_failed"
            atomic(folder / "complete.json", {"status": reason})
            print(case, reason, flush=True)
            return
        if digest(measures.base) != control["base"]:
            raise ValueError("calibration source changed")
        for group, methods in GROUPS.items():
            inputs = {name: tree for name, tree in full.items() if name in sources[group]}
            if not inputs:
                raise ValueError("no early inputs")
            runs = []
            for method in methods:
                row = measures.search(root, inputs, method, CAP, SEED, reduce=True)
                runs.append(row)
                print(case, group, method, row["status"], row["attempts"], flush=True)
            seal = folder / group / "sealed.json"
            if seal.exists():
                original = read(seal)
                for current, recorded in zip(runs, original, strict=True):
                    for k in ("planner_seconds", "seconds"):
                        current[k] = recorded[k]
            pin(seal, runs)
            outcomes[group] = inputs, runs

    # Every input is independently checked once. No gate can change a nomination.
    measures.audit(full, [m for _, rows in outcomes.values() for m in rows])
    for group, (inputs, rows) in outcomes.items():
        path = folder / group
        failed = measures.charge(inputs, rows)
        probes = {q["tree"] for m in rows for q in m["trace"]}
        targets = {row["solution"] for row in rows if row["solution"]}
        tested = {digest(measures.base), *map(digest, inputs.values()), *targets}
        tests = {k: dict(measures.tests[k]) for k in tested}
        for key in tested - targets:
            tests[key].pop("repeat", None)
        for key in targets:
            if tests[key]["passed"]:
                (path / (key + ".patch")).write_bytes(patch(measures.base, measures.trees[key]))
        result = {
            "instance": lock["tasks"][case]["id"],
            "base": control["base"],
            "identity": digest(read(path / "identity.json")),
            "pool": {name: pool[name] for name in sources[group]},
            "all_inputs_failed": failed,
            "elapsed": time.perf_counter() - started,
            "probes": {k: measures.probes[k] for k in probes},
            "tests": tests,
            "methods": rows,
        }
        atomic(path / "result.json", result)
        historical_row(path, control)
        print(case, group, "verified", [m["method"] for m in rows if m["accepted"]], flush=True)
    atomic(folder / "complete.json", {"status": "scored", "elapsed": time.perf_counter() - started})


def summary(folder, control):
    entry = read(folder / "complete.json")
    entry["case"] = folder.name
    entry["pool"] = read(folder / "pool.json")
    if entry["status"] == "scored":
        for name in GROUPS:
            item = historical_row(folder / name, control)
            if item["pool"] != {k: entry["pool"][k] for k in item["pool"]}:
                raise ValueError("input identity changed")
            item.pop("pool")
            item.pop("shared_wall_s")
            entry[name] = item
    elif entry["status"] == "no_inputs":
        if any("tree" in r for r in entry["pool"].values()):
            raise ValueError("nonempty pool")
    elif entry["status"] != "calibration_failed" or control["eligible"]:
        raise ValueError("unexpected exclusion")
    return entry


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["fetch", "run", "evidence"])
    p.add_argument("cases", nargs="*")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--root", type=Path, default=DATA / "expansion")
    p.add_argument("--out", type=Path, default=DATA / "expansion.jsonl")
    args = p.parse_args()
    cases = args.cases or list(EXPANSION)
    if len(cases) != len(set(cases)) or not set(cases) <= EXPANSION.keys():
        p.error("expected unique expansion cases")
    lock = manifest(expanded=True)
    if args.stage == "fetch":
        for name, *_ in read_predictions(lock, download=True):
            print("Verified", name, flush=True)
        for case, pool in candidates(lock, cases).items():
            prepare(lock, case)
            path = args.root / case / "review"
            path.mkdir(parents=True, exist_ok=True)
            for name, row in pool.items():
                if "patch" in row:
                    (path / (name + ".patch")).write_bytes(row["patch"].encode())
        print("Review proposed changes and upstream tests before running.")
    elif args.stage == "run":
        pools = candidates(lock, cases)
        with concurrent.futures.ProcessPoolExecutor(args.jobs) as workers:
            jobs = [workers.submit(replay, c, pools[c], args.root / c) for c in cases]
            for job in jobs:
                job.result()
    else:
        if args.cases:
            p.error("all assigned cases are required to publish results")
        data = [summary(args.root / c, read(DATA / "controls" / f"{c}.json")) for c in cases]
        save(args.out, data, lines=True)


if __name__ == "__main__":
    main()
