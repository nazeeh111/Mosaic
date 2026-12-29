"""Measure a pinned, hand-written observer on every submission to SymPy 20438."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .alignment_study import costs
from .evidence import ROOT, read, require, sha
from .fresh_search import run_candidate
from .native import checkout
from .sources import DATA, build_pool, candidates, manifest, prepare, unpack
from .study import atomic, patch

CASE = "20438"
DRIVER = ROOT / "fixtures/sets.py"


def study():
    return next(
        r
        for r in map(json.loads, (ROOT / "results/expansion.jsonl").read_bytes().splitlines())
        if r.get("case") == CASE
    )


def stage(out):
    start = time.monotonic()
    original = study()
    lock = manifest(expanded=True)
    prepare(lock, CASE)
    pool = candidates(lock, [CASE])[CASE]
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "pool.json").exists():
        unpack(CASE, out / "source", include_tests=False)
    base, full = build_pool(CASE, out / "source", pool)
    require(pool == original["pool"] and sha(base) == original["expanded"]["base"], "cohort")
    trees = {sha(t): t for t in full.values()}
    for name in ("review", "trees"):
        (out / name).mkdir(exist_ok=True)
    for key, tree in sorted(trees.items()):
        p = out / "review" / f"{key}.patch"
        if not p.exists():
            p.write_bytes(patch(base, tree))
        require(p.read_bytes() == patch(base, tree), "changed tree")
    for key, tree in {sha(base): base, **trees}.items():
        p = out / "trees" / f"{key}.json"
        if not p.exists():
            atomic(p, tree)
        require(tree == read(p), "source changed")
    dest = out / "pool.json"
    if not dest.exists():
        atomic(
            dest,
            {
                "base": sha(base),
                "inputs": list(trees),
                "roster": sha(pool),
                "seconds": time.monotonic() - start,
            },
        )
    print(len(trees), "trees in", out / "review")


def programs(out):
    lock = manifest(expanded=True)
    prepare(lock, CASE)
    pin = study()
    pool = read(out / "pool.json")
    require(
        sha(pin["pool"]) == pool["roster"]
        and pin["expanded"]["base"] == pool["base"]
        and {v["tree"] for v in pin["pool"].values() if "tree" in v} == set(pool["inputs"])
        and len(pool["inputs"]) == 18,
        "different programs",
    )
    trees = {}
    for key in [pool["base"], *sorted(pool["inputs"])]:
        tree = read(out / "trees" / (key + ".json"))
        require(sha(tree) == key, "program mismatch")
        if trees:
            delta = (out / "review" / (key + ".patch")).read_bytes()
            require(delta == patch(trees[pool["base"]], tree), "review changed")
            require(sha(delta) == pin["expanded"]["gates"][key]["patch"], "archive changed")
        trees[key] = tree
    return trees[pool["base"]], trees


def invoke(root, mode):
    executable = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    command = [executable, "-IB", str(DRIVER), str(DATA / "deps"), mode]
    env = {"HOME": str(root), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "TZ": "UTC"}
    start, cpu = time.monotonic(), costs()
    try:
        child = subprocess.run(
            command, cwd=root, capture_output=True, env=env, timeout=300, check=False
        )
    except subprocess.TimeoutExpired:
        row = {"error": "timeout"}
    else:
        row = {"exit": child.returncode, "log": sha([sha(child.stdout), sha(child.stderr)])}
        try:
            require(not child.returncode, "process failed")
            values = json.loads(child.stdout)
            require(values.keys() == {"bits", "values"}, "missing result")
            row.update(values)
        except (ValueError, AttributeError):
            row.update(error="no valid result", tail=child.stderr.decode(errors="replace")[-1200:])
    return {**row, "seconds": time.monotonic() - start, "cpu": costs() - cpu}


def measure(out, mode):
    run = out / mode
    run.mkdir(exist_ok=True)
    start, cpu = time.monotonic(), costs()
    base, trees = programs(out)
    executable = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    version = subprocess.check_output(
        [executable, "-IB", "-c", "import sys;print(sys.version.split()[0])"], text=True
    ).strip()
    require(version.startswith("3.11."), "use the replay interpreter")
    pin = {
        "case": CASE,
        "mode": mode,
        "python": version,
        "study": sha(study()),
        "programs": list(trees),
        "drivers": {
            name: sha((ROOT / (name + ".py")).read_bytes())
            for name in (
                "expansion_checks",
                "fixtures/sets",
                "observe_sets",
                "fresh_search",
                "native",
            )
        },
    }
    if not (run / "identity.json").exists():
        atomic(run / "identity.json", pin)
    require(read(run / "identity.json") == pin, "execution drift")
    with checkout(CASE, tests=False) as root:
        if not (run / "setup.json").exists():
            atomic(run / "setup.json", {"seconds": time.monotonic() - start, "cpu": costs() - cpu})
        for key, tree in trees.items():
            path = run / (key + ".json")
            if not path.exists():
                start, cpu = time.monotonic(), costs()
                r = run_candidate(root, base, tree, lambda: invoke(root, mode))
                r.update(elapsed=time.monotonic() - start, child_cpu=costs() - cpu)
                atomic(path, r)
            row = read(path)
            require(row["tree"] == key, "wrong program")
            print(
                mode,
                key[:8],
                row.get("bits", row.get("error")),
                round(row["elapsed"], 2),
                flush=True,
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "forward", "reverse"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if args.stage == "prepare":
        stage(out)
    else:
        measure(out, args.stage)


if __name__ == "__main__":
    main()
