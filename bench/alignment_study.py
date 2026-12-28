"""Run and checkpoint public comparisons. No reference implementations or upstream tests."""

from __future__ import annotations

import argparse
import json
import os
import resource
import subprocess
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve

from .alignment_pool import ROOT, TASKS, TRIALS, load
from .evidence import read, require, sha
from .fresh_search import run_candidate
from .native import python
from .rebase import proposals
from .study import atomic, patch

ARMS = (
    "select",
    "whole",
    "consensus",
    "greedy",
    "additive",
    "evolve",
    "random",
    "paired",
    "adaptive",
    "merge",
    "v4",
    "v5",
    "expanded",
    "local",
)
LIMIT = 8
SEED = 378
DRIVER = ROOT / "fixtures/alignment.py"


def costs():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def invoke(case, root):
    command = [python(case), "-IB", str(DRIVER), case, str(TRIALS / "deps")]
    start, cpu = time.monotonic(), costs()
    env = {"HOME": str(root), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "TZ": "UTC"}
    try:
        child = subprocess.run(
            command, cwd=root, capture_output=True, env=env, timeout=300, check=False
        )
    except subprocess.TimeoutExpired:
        row = {"error": "timeout"}
    else:
        try:
            require(child.returncode == 0, "child failed")
            result = json.loads(child.stdout)
            require(isinstance(result, dict) and set(result) == {"checks"}, "bad check driver")
            checks = result["checks"]
            require(
                isinstance(checks, dict)
                and checks
                and all(type(v) is bool for v in checks.values()),
                "bad check values",
            )
            row = {"checks": checks}
        except ValueError:
            row = {
                "error": "invalid result",
                "exit": child.returncode,
                "tail": child.stderr.decode(errors="replace")[-1200:],
            }
        row["log"] = sha([sha(child.stdout), sha(child.stderr)])
    return {**row, "cpu": costs() - cpu, "seconds": time.monotonic() - start}


def local(space):
    """Unranked donor crossover on the same retained sites, without gain tests."""
    for bit, site in space.propagated.items():
        if site["kind"] != "align":
            continue
        left, right = site["support"]
        option = (left & right) | bit
        if space.valid(option) and space.parses(option):
            yield space.render(option), {"arm": "local", "edit": bit, "sources": [left, right]}


def search(name, base, inputs, names, evaluate):
    if name in ("merge", "select", "local"):
        known = {sha(base): base, **inputs}
        initial = {
            key: evaluate(v, "base" if i == 0 else "input", {})["passed"]
            for i, (key, v) in enumerate(known.items())
        }
        target = (1 << len(names)) - 1
        winner = next((k for k, r in initial.items() if r == target), None)
        if winner:
            return "selected", winner
        if name == "select":
            return "no_proposal", None
        choices = (
            proposals(known, initial, sha(base), alternate=False, limit=LIMIT)
            if name == "merge"
            else local(Space(base, list(inputs.values()), propagate=True))
        )
        seen = set(known)
        for tree, why in choices:
            key = sha(tree)
            if key in seen:
                continue
            seen.add(key)
            if evaluate(tree, "search", why)["passed"] == target:
                return "recovered", key
            if len(seen) - len(known) >= LIMIT:
                return "budget", None
        return "no_proposal", None

    expanded = name in ("v4", "v5", "expanded")
    space = Space(base, list(inputs.values()), propagate=expanded, align=name != "v4")
    if name == "expanded":
        # Preserve all generated items, dependencies and donor accounting.
        # Only disable the early propagation proposals.
        space.project = False
        space.propagated = {}
    result = solve(
        space,
        names,
        evaluate,
        budget=LIMIT,
        seed=SEED,
        reduce=False,
        method="adaptive" if expanded else name,
    )
    return result["status"], sha(space.render(result["winner"])) if result[
        "winner"
    ] is not None else None


def run_search(name, base, pool, names, measure):
    calls = []
    skipped = 0.0
    cpu = 0.0

    def evaluate(tree, role, why=None):
        nonlocal skipped, cpu
        start, tick = time.monotonic(), time.process_time()
        key = sha(tree)
        observation = measure(tree)
        calls.append({"tree": key, "role": role, **({"decision": why} if why else {})})
        skipped += time.monotonic() - start
        cpu += time.process_time() - tick
        return {"passed": observation["bits"]}

    start, tick = time.monotonic(), time.process_time()
    status, winner = search(name, base, pool, names, evaluate)
    return {
        "trace": calls,
        "winner": winner,
        "status": status,
        "planning": max(0, time.monotonic() - start - skipped),
        "planning_cpu": max(0, time.process_time() - tick - cpu),
    }


def identity(case, pool):
    files = [
        Path(__file__),
        DRIVER,
        ROOT / "alignment_pool.py",
        ROOT / "rebase.py",
        ROOT / "fresh_search.py",
        ROOT / "study.py",
        ROOT / "sources.py",
        *sorted((ROOT.parent / "mosaic").glob("*.py")),
    ]
    return {
        "case": case,
        "pool": pool,
        "arms": list(ARMS),
        "seed": SEED,
        "limit": LIMIT,
        "files": {str(p.relative_to(ROOT.parent)): sha(p.read_bytes()) for p in files},
        "python": sha(Path(python(case)).resolve().read_bytes()),
        "deps": {
            str(p.relative_to(TRIALS / "deps")): sha(p.read_bytes())
            for p in sorted((TRIALS / "deps").rglob("*.py"))
        },
        "tzdata": sha(Path("/usr/share/zoneinfo/tzdata.zi").read_bytes()),
    }


def case_run(case):
    folder = TRIALS / case
    root = folder / "source"
    out = folder / "public"
    out.mkdir(exist_ok=True)
    pool, base, inputs = load(case)
    meta = identity(case, pool)
    lock = out / "identity.json"
    if not lock.exists():
        atomic(lock, meta)
    require(read(lock) == meta, "study changed")
    names = []
    records = {}

    def measure(tree):
        key = sha(tree)
        if key in records:
            return records[key]
        path = out / (key + ".json")
        delta = patch(base, tree)
        if not path.exists():
            review = folder / "review" / (key + ".patch")
            if not review.exists():
                review.write_bytes(delta)
            require(review.read_bytes() == delta, "different source")
            start = time.monotonic()
            tick = costs()
            row = run_candidate(root, base, tree, lambda: invoke(case, root))
            row["elapsed"] = time.monotonic() - start
            row["child_cpu"] = costs() - tick
            atomic(path, row)
            print(
                case,
                key[:8],
                row.get("error", sum(row.get("checks", {}).values())),
                round(row["elapsed"], 2),
                flush=True,
            )
        row = read(path)
        require(row["tree"] == key and row["patch"] == sha(delta), "different program")
        checks = row.get("checks")
        if not names:
            require(
                key == pool["base"] and checks and False in checks.values(), "no negative control"
            )
            names.extend(sorted(checks))
        if checks is not None:
            require(sorted(checks) == names, "test set changed")
            bits = sum(1 << j for j, n in enumerate(names) if checks[n])
        else:
            require(row.get("error"), "unexplained missing observation")
            bits = None
        records[key] = {**{k: v for k, v in row.items() if k != "tail"}, "bits": bits}
        return records[key]

    measure(base)
    for v in inputs.values():
        measure(v)
    decisions = {}
    for arm in ARMS:
        f = out / (arm + ".json")
        if f.exists():
            saved = read(f)
            measured = run_search(arm, base, inputs, names, measure)
            for key in ("trace", "winner", "status"):
                require(measured[key] == saved[key], "different search")
        else:
            saved = run_search(arm, base, inputs, names, measure)
            atomic(f, saved)
        decisions[arm] = saved
        print(
            case,
            arm,
            saved["status"],
            (saved["winner"] or "-")[:8],
            len(saved["trace"]),
            flush=True,
        )
    final = {"identity": sha(meta), "names": names, "methods": decisions, "observations": records}
    seal = out / "sealed.json"
    if not seal.exists():
        atomic(seal, final)
    require(read(seal) == final, "sealed decisions changed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cases", nargs="*")
    args = p.parse_args()
    require(set(args.cases) <= TASKS.keys(), "unknown case")
    for case in args.cases or TASKS:
        case_run(case)


if __name__ == "__main__":
    main()
