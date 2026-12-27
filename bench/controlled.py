"""Seeded comparisons using controlled faults in pinned open-source functions."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.search import METHODS, feedback, fit
from mosaic.workspace import digest

from .kernels import DEVELOPMENT, FRESH, TRANSFER, Kernel, walk
from .sources import DATA


def timer():
    return time.perf_counter(), time.process_time()


def elapsed(start):
    return {"wall": time.perf_counter() - start[0], "cpu": time.process_time() - start[1]}


def trial(kernel, seed, phase, policy=None):
    start = timer()
    baseline = kernel.broken(seed)
    runs = [walk(baseline, kernel.sites, i, seed, kernel.measure) for i in range(4)]
    snapshots = list(dict.fromkeys(text for r in runs for text in r))
    terminals = list(dict.fromkeys(r[-1] for r in runs))
    cost = elapsed(start)
    task = digest([kernel.name, baseline])
    trials = {}
    proposed = {}
    methods = ["adaptive"] if phase == "train" else ["select", *METHODS, "terminals", "trained"]
    for method in methods:
        began = timer()
        inputs = terminals if method == "terminals" else snapshots
        space = Space({"kernel.py": baseline}, [{"kernel.py": s} for s in inputs])

        def measure(tree, role):
            return {"passed": kernel.measure(tree["kernel.py"])}

        algorithm = method if method in METHODS else "adaptive"
        plan = solve(
            space,
            list(map(str, range(len(kernel.public)))),
            measure,
            budget=0 if method == "select" else 8,
            method=algorithm,
            seed=seed,
            policy=policy["order"] if method == "trained" else None,
        )
        trials[method] = (plan, elapsed(began))
        if plan["winner"] is not None:
            proposed[method] = space.render(plan["winner"])["kernel.py"]
    # No held-out outcome is read until all proposals for an episode are sealed.
    audit_start = timer()
    target = (1 << len(kernel.public)) - 1
    gate = (1 << len(kernel.private)) - 1

    def accepts(s):
        return kernel.measure(s) == target and kernel.measure(s, True) == gate

    original = [s for s in snapshots if accepts(s)]
    negative = not accepts(baseline)
    audit = elapsed(audit_start)
    record = {
        "task": task,
        "kernel": kernel.name,
        "seed": seed,
        "faulty": negative,
        "original_pass": bool(original),
        "agents": 4,
        "agent_evaluations": sum(map(len, runs)),
        "snapshots": len(snapshots),
        "terminals": len(terminals),
        "generation": cost,
        "audit": audit,
        "methods": {},
    }
    for method, (plan, effort) in trials.items():
        began = timer()
        candidate = proposed.get(method)
        ok = bool(candidate is not None and accepts(candidate))
        novel = negative and not original and ok and candidate not in snapshots
        check = elapsed(began)
        record["methods"][method] = {
            "status": plan["status"],
            "queries": len(plan["trace"]),
            "extra": plan["attempts"],
            "result": digest(candidate) if candidate else None,
            "passed": ok,
            "novel": novel,
            "exact": candidate == kernel.text,
            "gate_rejected": candidate is not None and not ok,
            "total": {k: cost[k] + effort[k] + check[k] + audit[k] for k in ("wall", "cpu")},
        }
    if phase == "train" and record["methods"]["adaptive"]["novel"]:
        record["votes"] = feedback(trials["adaptive"][0], True)
    return record


def train(records):
    sources = {}
    for row in records:
        if "votes" in row:
            sources.setdefault(row["task"], {"task": row["task"], "votes": row["votes"]})
    return fit(sources.values())


def run(phase, folder, episodes=24):
    started = timer()
    folder.mkdir(exist_ok=True, parents=True)
    policy_file = folder / "policy.json"
    policy = json.loads(policy_file.read_text()) if phase in ("test", "fresh") else None
    rows = []
    for name in {"train": DEVELOPMENT, "test": TRANSFER, "fresh": FRESH}[phase]:
        kernel = Kernel(name)
        print(name, "sites", len(kernel.sites), flush=True)
        for i in range(episodes):
            row = trial(kernel, (9900 if phase == "fresh" else 7100) + i, phase, policy)
            if policy and row["task"] in policy["tasks"]:
                raise ValueError("transfer leakage")
            rows.append(row)
        batch = rows[-episodes:]
        print(
            name,
            "previously solved",
            sum(r["original_pass"] for r in batch),
            {m: sum(r["methods"][m]["novel"] for r in batch) for m in batch[0]["methods"]},
            flush=True,
        )
    if phase == "train":
        policy = train(rows)
        policy_file.write_text(json.dumps(policy, indent=2) + "\n")
        print("order", policy["order"], "sources", len(policy["tasks"]), flush=True)
    result = {
        "phase": phase,
        "policy": digest(policy),
        "elapsed": elapsed(started),
        "rows": rows,
        "external_inference_usd": 0,
        "model_calls": 0,
    }
    (folder / f"{phase}.json").write_text(json.dumps(result, sort_keys=True) + "\n")
    print("elapsed", result["elapsed"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["train", "test", "fresh"])
    parser.add_argument("--out", type=Path, default=DATA / "controlled")
    args = parser.parse_args()
    run(args.phase, args.out)
