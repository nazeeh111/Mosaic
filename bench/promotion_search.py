"""Execute the disclosed SymPy comparison with no access to new upstream measurements."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .alignment_study import costs, run_search
from .evidence import ROOT, read, require, sha
from .fresh_search import run_candidate
from .native import checkout
from .observe_sets import CASE, DATA, programs, study
from .probes import NAMES
from .promotion import discover
from .study import atomic, patch
from .verify_fresh import write

CHECKS = [*NAMES[CASE], "symmetry", "equal", "explicit"]
ARMS = ("select", "adaptive", "greedy", "whole", "random", "merge")
MOVES = ("joint", "override", "dispatch", "provider", "single", "single-dispatch")
DRIVER = ROOT / "fixtures/promotion.py"


def pinned(path, value):
    if not path.exists():
        atomic(path, value)
    require(read(path) == value, "different measurement " + path.name)


def invoke(root):
    executable = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    env = {"HOME": str(root), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "TZ": "UTC"}
    start, cpu = time.monotonic(), costs()
    try:
        child = subprocess.run(
            [executable, "-IB", str(DRIVER), str(DATA / "deps")],
            cwd=root,
            capture_output=True,
            check=False,
            env=env,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        row = {"error": "timeout"}
    else:
        row = {"exit": child.returncode, "log": sha([sha(child.stdout), sha(child.stderr)])}
        try:
            require(not child.returncode, "driver failed")
            output = json.loads(child.stdout)
            require(
                output.keys() == {"checks", "exceptions"}
                and output["checks"].keys() == set(CHECKS)
                and all(type(b) is bool for b in output["checks"].values()),
                "invalid response",
            )
            row.update(output)
        except (ValueError, AttributeError):
            row.update(
                error="no valid response", tail=child.stderr.decode(errors="replace")[-1200:]
            )
    return {**row, "cpu": costs() - cpu, "seconds": time.monotonic() - start}


def materialize(base, inputs):
    start, cpu = time.monotonic(), time.process_time()
    (rule,) = discover(base, inputs)
    variants = dict(rule.assemble(base, inputs))
    require(tuple(variants) == MOVES, "different moves")
    elapsed = time.monotonic() - start
    spent = time.process_time() - cpu
    start, cpu = time.monotonic(), time.process_time()
    single = {rule.provider: inputs[rule.provider]}
    (alone,) = discover(base, single, single=True)
    alternatives = dict(alone.assemble(base, single))
    require(
        alternatives.keys() == set(MOVES[2:])
        and all(variants[k] == t for k, t in alternatives.items()),
        "single-source ablation",
    )
    info = {
        "route": asdict(rule),
        "proposals": {k: sha(v) for k, v in variants.items()},
        "planning": elapsed,
        "planning_cpu": spent,
        "alone": asdict(alone),
        "alone_planning": time.monotonic() - start,
        "alone_cpu": time.process_time() - cpu,
    }
    return variants, info


def prepare(folder, base, inputs):
    variants, meta = materialize(base, inputs)
    for key, t in variants.items():
        delta = patch(base, t)
        p = folder / "review" / (key + ".patch")
        if not p.exists():
            p.write_bytes(delta)
        require(p.read_bytes() == delta, "changed patch")
        print(key, sha(t)[:10], len(delta), flush=True)
    p = folder / "plan.json"
    if p.exists():
        for key in ("planning", "planning_cpu", "alone_planning", "alone_cpu"):
            meta[key] = read(p)[key]
    pinned(p, meta)
    return variants


def compare(folder, root, base, inputs, variants, stage):
    observations = {}

    def query(t):
        key = sha(t)
        if key in observations:
            return observations[key]
        path = folder / "runs" / (key + ".json")
        delta = patch(base, t)
        if not path.exists():
            start, cpu = time.monotonic(), costs()
            row = run_candidate(root, base, t, lambda: invoke(root))
            row.update(elapsed=time.monotonic() - start, child_cpu=costs() - cpu)
            checks = row.get("checks")
            row["bits"] = sum(1 << i for i, n in enumerate(CHECKS) if checks[n]) if checks else None
            atomic(path, row)
            print(key[:10], row["bits"], row.get("error", ""), round(row["elapsed"], 2), flush=True)
        row = read(path)
        require(row["tree"] == key and row["patch"] == sha(delta), "wrong program")
        observations[key] = row
        return row

    if stage == "moves":
        for name, t in variants.items():
            require(
                (folder / "review" / (name + ".patch")).read_bytes() == patch(base, t),
                "review changed",
            )
            query(t)
        return
    if stage == "inputs":
        for t in (base, *inputs.values()):
            query(t)
        return
    decisions = {}
    for arm in ARMS:
        result = run_search(arm, base, inputs, CHECKS, query)
        path = folder / (arm + ".json")
        if path.exists():
            for k in ("planning", "planning_cpu"):
                result[k] = read(path)[k]
        pinned(path, result)
        decisions[arm] = result
        print(arm, result["status"], len(result["trace"]), flush=True)
    for tree in variants.values():
        query(tree)
    return {
        "identity": read(folder / "identity.json"),
        "plan": read(folder / "plan.json"),
        "decisions": decisions,
        "runs": {k: {n: v for n, v in r.items() if n != "tail"} for k, r in observations.items()},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("prepare", "moves", "inputs", "compare"))
    p.add_argument("--pool", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    folder = args.out.resolve()
    for name in ("review", "runs"):
        (folder / name).mkdir(exist_ok=True, parents=True)
    start, cpu = time.monotonic(), costs()
    base, trees = programs(args.pool.resolve())
    inputs = {k: t for k, t in trees.items() if t != base}
    files = (
        "promotion_search",
        "promotion",
        "observe_sets",
        "alignment_study",
        "rebase",
        "fresh_search",
        "study",
        "fixtures/promotion",
        "expansion_checks",
        "native",
    )
    executable = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    version = subprocess.check_output(
        [executable, "-IB", "-c", "import sys;print(sys.version.split()[0])"], text=True
    ).strip()
    require(version.startswith("3.11."), "use a Python 3.11 test interpreter")
    need = {
        "base": sha(base),
        "inputs": list(inputs),
        "study": sha(study()),
        "checks": CHECKS,
        "python": version,
        "drivers": {n: sha((ROOT / (n + ".py")).read_bytes()) for n in files},
        "engine": {p.name: sha(p.read_bytes()) for p in (ROOT.parent / "mosaic").glob("*.py")},
    }
    pinned(folder / "identity.json", need)
    require(args.stage == "prepare" or (folder / "plan.json").exists(), "prepare first")
    variants = prepare(folder, base, inputs)
    if args.stage == "prepare":
        return
    with checkout(CASE, tests=False) as root:
        setup = folder / ("setup-" + args.stage + ".json")
        if not setup.exists():
            atomic(setup, {"seconds": time.monotonic() - start, "child_cpu": costs() - cpu})
        result = compare(folder, root, base, inputs, variants, args.stage)
        if result:
            result["setup"] = {p.stem: read(p) for p in folder.glob("setup-*.json")}
            result["seal"] = sha(result)
            write(folder / "promotion-search.json.gz", result)
            print("sealed", result["seal"])


if __name__ == "__main__":
    main()
