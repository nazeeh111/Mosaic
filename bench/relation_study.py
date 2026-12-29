"""Choose a finite-relation repair using only the disclosed comparisons."""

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
from .native import apply_bytes, checkout, upstream_diff
from .observe_sets import CASE, DATA, programs
from .promotion_search import CHECKS, materialize
from .relations import OTHERS, PRIMARY, fit, proposals
from .study import atomic, patch
from .verify_fresh import RESULTS, read_gz, write
from .verify_promotion import GRADE, PUBLIC

NAMES = [*CHECKS, "strict", "interval_equality", "empty_equality", "symbolic"]
OUTPUT = RESULTS / "relation-search.json.gz"
DRIVER = ROOT / "fixtures/relations.py"
HELD = "628b6f4a4e3a8dbdfa1a1a29dbe66227bc35ad9188f9a4a619b0ae6aa4cb2ba5"


def timer():
    return time.monotonic(), time.process_time() + costs()


def spent(t):
    wall, cpu = timer()
    return {"seconds": wall - t[0], "cpu": cpu - t[1]}


def design(pool):
    start = timer()
    base, initial = programs(pool)
    inputs = {k: v for k, v in initial.items() if v != base}
    earlier = read_gz(PUBLIC)
    old, price = materialize(base, inputs)
    require(price["proposals"] == earlier["plan"]["proposals"], "changed donor programs")
    setup = spent(start)
    start = timer()
    proof = fit()
    trees = dict(proposals(old, proof))
    think = spent(start)
    require(
        len({sha(t) for t in trees.values()} - earlier["runs"].keys()) == len(trees), "duplicate"
    )
    trees.update(base=base, prior=old["joint"], prior_single=old["single-dispatch"])
    provider = earlier["plan"]["route"]["provider"]
    greedy = inputs[provider].copy()
    path = "sympy/core/relational.py"
    greedy[path] = inputs["1909cbdbb340c4dbef2348170eb2f2fb09f24257c0e7679225bbe91b43aa0ecd"][path]
    require(sha(greedy) == earlier["decisions"]["greedy"]["winner"], "different greedy control")
    trees["greedy"] = greedy
    # Construct the historical control only after all proposals already exist.
    with checkout(CASE, tests=False) as root:
        apply_bytes(root, upstream_diff(CASE, False))
        trees["reference"] = {p: (root / p).read_bytes().decode() for p in base}
    require(
        sha(trees["reference"]) == read_gz(GRADE)["control-reference"]["tree"], "reference drift"
    )
    meta = {
        "past": earlier["seal"],
        "training": sha(GRADE.read_bytes()),
        "proof": proof,
        "trees": {n: sha(t) for n, t in trees.items()},
        "setup": setup,
        "planning": think,
        "drivers": {
            f: sha((ROOT / (f + ".py")).read_bytes())
            for f in (
                "relations",
                "partial_logic",
                "relation_study",
                "fixtures/relations",
                "fixtures/promotion",
                "expansion_checks",
            )
        },
        "held": HELD,
        "names": NAMES,
    }
    return trees, meta


def invoke(root):
    executable = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    env = {"HOME": str(root), "LANG": "C", "PATH": os.defpath, "LC_ALL": "C", "TZ": "UTC"}
    started = timer()
    try:
        child = subprocess.run(
            [executable, "-IB", str(DRIVER), str(DATA / "deps")],
            cwd=root,
            env=env,
            capture_output=True,
            timeout=300,
            check=False,
        )
    except subprocess.TimeoutExpired:
        row = {"error": "timeout"}
    else:
        row = {"exit": child.returncode, "log": sha([sha(child.stdout), sha(child.stderr)])}
        try:
            require(child.returncode == 0, "checker failed")
            values = json.loads(child.stdout)
            require(
                set(values) == {"checks", "errors"}
                and set(values["checks"]) == set(NAMES)
                and all(type(v) is bool for v in values["checks"].values()),
                "bad checks",
            )
            row.update(values)
        except (TypeError, ValueError):
            row.update(
                error="invalid observation", tail=child.stderr.decode(errors="replace")[-1200:]
            )
    return {**row, **spent(started)}


def run(folder, pool, stage):
    prepare = stage == "prepare"
    review = folder / "review"
    meta = folder / "plan.json"
    start = timer()
    trees, info = design(pool)
    if prepare and not meta.exists():
        review.mkdir(parents=True, exist_ok=True)
        atomic(meta, info)
    for name in ("planning", "setup"):
        info[name] = read(meta)[name]
    require(sha(info) == sha(read(meta)), "plan changed")
    base = trees["base"]
    for label, tree in trees.items():
        key = sha(tree)
        file = review / (label + ".patch")
        diff = patch(base, tree)
        if prepare and not file.exists():
            with file.open("xb") as f:
                f.write(diff)
        require(file.read_bytes() == diff, "review required")
        if prepare:
            print(label, key[:10], len(diff), flush=True)
    if prepare:
        path = folder / "prepared.json"
        if not path.exists():
            atomic(path, spent(start))
        return

    results = {}
    with checkout(CASE, tests=False) as root:
        setup = folder / "setup.json"
        if not setup.exists():
            atomic(setup, spent(start))
        for name in ("base", "reference", "prior", "prior_single", "greedy", *PRIMARY, *OTHERS):
            file = folder / (name + ".json")
            tree = trees[name]
            if not file.exists():
                now = timer()
                row = run_candidate(root, base, tree, lambda: invoke(root))
                row["charge"] = spent(now)
                atomic(file, row)
            r = read(file)
            require(
                r["tree"] == sha(tree)
                and r["patch"] == sha((review / (name + ".patch")).read_bytes()),
                "wrong program",
            )
            results[name] = {k: v for k, v in r.items() if k != "tail"}
            print(
                name,
                r.get("error") or [k for k, v in r["checks"].items() if not v],
                round(r["charge"]["seconds"], 2),
                flush=True,
            )
    passed = [k for k, r in results.items() if r.get("checks") and all(r["checks"].values())]
    selected = next((k for k in PRIMARY if k in passed), None)
    result = {
        "plan": info,
        "prepared": read(folder / "prepared.json"),
        "setup": read(setup),
        "results": results,
        "passes": passed,
        "selected": selected,
    }
    result["seal"] = sha(result)
    dest = folder / OUTPUT.name
    if not dest.exists():
        write(dest, json.loads(json.dumps(result)))
    require(sha(read_gz(dest)) == sha(result), "frozen result drift")
    print(result["seal"], selected, passed)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("prepare", "measure"))
    p.add_argument("--pool", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    run(a.out.resolve(), a.pool.resolve(), a.stage)


if __name__ == "__main__":
    main()
