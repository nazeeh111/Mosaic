"""Measure the sealed Django public feedback workload on reviewed archives."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from .evidence import require, sha
from .fallback_pool import CASE, load
from .fallback_timing_worker import BASE, PANEL, WINNER, reviewed
from .fallback_trial import CHECK, choose, elapsed, place, probe, tick
from .fallback_verify import PUBLIC, clock
from .native import DATA, HERE, apply_bytes, checkout, python, read
from .study import atomic, patch
from .verify_fresh import read_gz, write

SEALED = "f00dc6054f8f18c9b5e23ffa79c6483f19e187af8942b789154f8926b4841fc1"
WORKER = HERE / "fallback_timing_worker.py"
SCRIPTS = (WORKER, CHECK, HERE / "expansion_checks.py", HERE / "probes.py")
METHODS = ("adaptive", "single", "agreement")
ARMS = ("fresh", "bytecode", "methods")
ORDER = [(a, False) for a in ARMS] + [(a, True) for a in reversed(ARMS)]


def public():
    require(sha(PUBLIC.read_bytes()) == SEALED, "public trace changed")
    trial = read_gz(PUBLIC)
    keys = list(dict.fromkeys(k for name in METHODS for k in trial["methods"][name]["trials"]))
    require(sha(keys) == PANEL, "panel changed")
    return trial, keys


def decisions(base, inputs, observe):
    result = {}
    for name in METHODS:
        plan = choose(name, base, inputs, observe)
        result[name] = {k: plan[k] for k in ("trials", "best", "details")}
    return sha(result)


def reconstruct(trial):
    base, inputs, roster = load()
    require(sha(roster) == sha(trial["roster"]), "changed archive")
    trees = {}

    def observe(k, tree):
        trees[k] = tree
        return trial["observations"][k][0]

    require(decisions(base, inputs, observe) == expected(trial), "decision drift")
    reviewed(trees)
    require(sha(patch(base, trees[WINNER])) == trial["confirm"][WINNER]["patch"], "wrong patch")
    return trees


def expected(trial):
    return sha(
        {m: {k: trial["methods"][m][k] for k in ("trials", "best", "details")} for m in METHODS}
    )


def worker(root, trees):
    child = subprocess.run(
        [python(CASE), "-I", "-B", str(WORKER), str(DATA / "deps")],
        input=json.dumps(trees).encode(),
        cwd=root,
        capture_output=True,
        check=False,
        timeout=360,
        env={"LANG": "C", "PATH": os.defpath, "HOME": str(root), "TZ": "UTC", "LC_ALL": "C"},
    )
    if child.returncode:
        raise RuntimeError(child.stderr.decode(errors="replace")[-1500:])
    return json.loads(child.stdout)


def collect(root, arm, trees):
    observed, misses = {}, []
    launches = int(arm != "fresh")
    if arm == "methods":
        observed = worker(root, trees)
        misses = [k for k in trees if k not in observed]
    elif arm == "bytecode":
        # Both orders start with a compilable tree. Count that test as the warm-up.
        place(root, next(iter(trees.values())))
        observed = worker(root, {})
    for key, tree in trees.items():
        if key not in observed:
            observed[key] = probe(root, tree)[:2]
            launches += observed[key][1] != ["syntax"]
    cached = list(root.rglob("*.pyc"))
    for path in cached:
        require(
            arm == "bytecode" and not path.name.startswith(("boundfield.", "widgets.")),
            "unexpected bytecode",
        )
        path.unlink()  # Keep confirmations cold, including in the bytecode run.
    require(bool(cached) == (arm == "bytecode"), "missing cache")
    return {
        "observations": observed,
        "misses": misses,
        "cached": len(cached),
        "order": sha(list(trees)),
        "probe_processes": launches,
    }


def measure(arm, reverse, trial, sources):
    started = phase = tick()
    times = {}

    def mark(name):
        nonlocal phase
        times[name] = elapsed(phase)
        phase = tick()

    trees = dict(reversed(sources.items())) if reverse else sources
    with checkout(CASE, tests=False) as root:
        base = trees[BASE]
        require(read(root, CASE) == base, "wrong checkout")
        mark("checkout")
        row = collect(root, arm, trees)
        mark("probe")
        inputs = {k: trees[k] for k in trial["inputs"]}
        try:
            choice = decisions(base, inputs, lambda k, t: row["observations"][k][0])
        except KeyError:
            choice = None  # Changed feedback asked for a tree outside the reviewed panel.
        mark("decide")
        place(root, base)
        apply_bytes(root, patch(base, trees[WINNER]))
        require(read(root, CASE) == trees[WINNER], "wrong applied bytes")
        mark("apply")
        confirm = [probe(root, trees[WINNER])[:2] for _ in range(2)]
        mark("confirm")
    mark("cleanup")
    return dict(
        row,
        arm=arm,
        reverse=reverse,
        decisions=choice,
        confirm=confirm,
        times=times,
        total=elapsed(started),
    )


def run(folder):
    folder.mkdir(parents=True)
    start = tick()
    trial, _ = public()
    trees = reconstruct(trial)
    files = [Path(python(CASE)), *SCRIPTS]
    data = {
        "public": SEALED,
        "files": {p.name: sha(p.read_bytes()) for p in files},
        "setup": elapsed(start),
        "runs": [],
    }
    atomic(folder / "setup.json", data)
    for i, (arm, reverse) in enumerate(ORDER):
        row = measure(arm, reverse, trial, trees)
        atomic(folder / f"{i}.json", row)
        data["runs"].append(row)
        print(arm, reverse, row["times"], row["total"], flush=True)
    data["total"] = elapsed(start)
    write(folder / "timing.json.gz", data)
    return data


def verify(data):
    trial, keys = public()
    require(data["public"] == SEALED, "trace identity")
    for script in SCRIPTS:
        require(data["files"][script.name] == sha(script.read_bytes()), "changed runner")
    reference = {k: trial["observations"][k][:2] for k in keys}
    valid = {k for k, v in reference.items() if v[1] != ["syntax"]}
    totals = {arm: clock(data["setup"]) for arm in ARMS}
    for row, (arm, reverse) in zip(data["runs"], ORDER, strict=True):
        require(row["arm"] == arm and row["reverse"] is reverse, "schedule")
        require(row["order"] == sha(keys[::-1] if reverse else keys), "tree order")
        require(sha(row["observations"]) == sha(reference), "public mismatch")
        require(row["decisions"] == expected(trial), "decision drift")
        require(row["confirm"] == [[127, []], [127, []]], "fresh confirmation")
        cached = row["cached"]
        require(
            type(cached) is int and cached >= 0 and bool(cached) == (arm == "bytecode"), "bytecode"
        )
        misses = row["misses"]
        require(
            (not misses or arm == "methods")
            and len(set(misses)) == len(misses)
            and set(misses) <= valid,
            "invalid misses",
        )
        calls = 1 + len(misses) if arm == "methods" else len(valid)
        require(
            type(row["probe_processes"]) is int and row["probe_processes"] == calls,
            "test processes",
        )
        require(
            set(row["times"]) == {"checkout", "probe", "decide", "apply", "confirm", "cleanup"},
            "phase list",
        )
        sums = sum((clock(v) for v in row["times"].values()), clock([0, 0]))
        total = clock(row["total"])
        require(all(sums[k] <= total[k] + 0.00001 for k in sums), "phase charge")
        totals[arm] += total
    physical = sum((clock(r["total"]) for r in data["runs"]), clock(data["setup"]))
    require(physical <= clock(data["total"]), "wall or CPU accounting")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_mutually_exclusive_group(required=True)
    command.add_argument("--run", type=Path, help="new private results directory")
    command.add_argument("--verify", type=Path, help="offline receipt")
    args = parser.parse_args()
    print(json.dumps(verify(run(args.run) if args.run else read_gz(args.verify)), indent=2))
