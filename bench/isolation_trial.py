"""Controlled multi-module trials using deterministic repair workers and private Git repositories."""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from mosaic.audit import audit
from mosaic.engine import recover
from mosaic.execution import evaluate
from mosaic.ledger import Ledger
from mosaic.workspace import Workspace, git

from .evidence import ROOT, read, require, sha
from .fixtures.module_trial import stable
from .kernels import DEVELOPMENT, FRESH, TRANSFER, Kernel, flip, walk
from .relation_study import spent, timer
from .study import atomic

NAMES = (*DEVELOPMENT, *TRANSFER, *FRESH)
SEED = 290001
DRIVER = ROOT / "fixtures/module_trial.py"
ARMS = ("shared", "cold", "batch", "ordered")
COMMAND = ["{python}", "-IB", "check.py"]


def kernels(names=NAMES):
    return {name: Kernel(name) for name in names}


def generate(modules, seed):
    rng = random.Random(seed)
    base = {n + ".py": flip(k.text, rng.choice(k.sites)) for n, k in modules.items()}
    visits = []
    for agent in range(4):
        order = list(modules)
        rng.shuffle(order)
        current = dict(base)
        for name in order:
            k = modules[name]
            path = name + ".py"
            variants = walk(base[path], k.sites, agent, rng.randrange(1 << 31), k.measure)
            for text in variants:
                current[path] = text
                visits.append((agent, current.copy()))
    return base, visits


def examples(k):
    own = {key: value for key, value in k.env.items() if key in ("suffixes", "EASTER_WESTERN")}
    return {
        "env": repr(own),
        "fn": k.fn,
        "samples": [[repr(q), stable(answer)] for q, answer in k.public],
    }


def spec(arm):
    names = sorted([*NAMES, "joint"])
    common = {
        "version": 1,
        "goal": "Restore all twelve functions",
        "timeout": 120,
        "paths": [n + ".py" for n in NAMES],
    }
    if arm == "batch":
        return {**common, "probe": {"names": names, "argv": [*COMMAND, "batch"]}}
    return {
        **common,
        "checks": {n: [*COMMAND, n] for n in names},
        "isolate": {n: [n + ".py"] for n in NAMES},
        "defer": names if arm == "ordered" else ["joint"],
    }


def prepare(folder):
    start = timer()
    modules = kernels()
    setup = spent(start)
    start = timer()
    base, visits = generate(modules, SEED)
    generation = spent(start)
    repo = folder / "repo"
    repo.mkdir(parents=True)
    start = timer()
    git(repo, "init", "-q")
    (repo / "check.py").write_bytes(DRIVER.read_bytes())
    samples = {n: examples(k) for n, k in modules.items()}
    atomic(repo / "examples.json", samples)
    for p, v in base.items():
        (repo / p).write_bytes(v.encode())
    git(repo, "add", ".")
    git(
        repo,
        "-c",
        "user.name=Mosaic",
        "-c",
        "user.email=benchmark@localhost",
        "commit",
        "-qm",
        "base",
    )
    atomic(folder / "visits.json", visits)
    configs = {a: spec(a) for a in ARMS}
    pin = {
        "seed": SEED,
        "base": sha(base),
        "visits": sha(visits),
        "examples": sha(samples),
        "roster": [[agent, sha(t)] for agent, t in visits],
        "configs": configs,
        "driver": sha(DRIVER.read_bytes()),
        "version": sys.version.split()[0],
        "setup": setup,
        "generation": generation,
        "fixture": spent(start),
    }
    atomic(folder / "plan.json", pin)
    print(len(visits), "observations", len({sha(t) for _, t in visits}), "distinct trees")
    ws = Workspace(repo, folder / "calibration", "HEAD", spec("batch"))
    for name, tree in (
        ("base", base),
        ("reference", {n + ".py": k.text for n, k in modules.items()}),
    ):
        row = evaluate(ws, tree)
        atomic(folder / (name + ".json"), row)
        print(name, row["checks"], row["error"])
        require(
            row["passed"] == (0 if name == "base" else ws.target)
            or (
                name == "base"
                and row["passed"] is not None
                and not any(row["checks"][n] for n in NAMES)
            ),
            "calibration failure",
        )


def live(folder, arm):
    pin = read(folder / "plan.json")
    config = pin["configs"][arm]
    repo = folder / "repo"
    visits = read(folder / "visits.json")
    require(
        sha(visits) == pin["visits"]
        and config == spec(arm)
        and pin["version"] == sys.version.split()[0],
        "changed workers",
    )
    require(
        read(folder / "reference.json")["passed"] == 8191
        and set(read(folder / "base.json")["checks"]) == set(NAMES) | {"joint"}
        and all(not read(folder / "base.json")["checks"][n] for n in NAMES),
        "missing controls",
    )
    dest = folder / arm
    start = timer()
    with Ledger(dest, repo, config) as log:
        ws = log.ws
        require(
            sha(ws.base) == pin["base"]
            and sha(ws.files["check.py"][0]) == pin["driver"]
            and sha(json.loads(ws.files["examples.json"][0])) == pin["examples"],
            "changed base",
        )
        for i, (agent, tree) in enumerate(visits):
            log.record(str(agent), str(i), tree)
        load = spent(start)
        print(arm, "imported", len(visits), load, flush=True)
        start = timer()
        report, path = recover(log, budget=1, repeat=2, reduce=False, reuse=arm == "shared")
        elapsed = spent(start)
        atomic(
            folder / (arm + "-search.json"), {"report": path.name, "load": load, "search": elapsed}
        )
        print(arm, report["status"], report["cost"]["test_processes"], elapsed, flush=True)
        start = timer()
        require(audit(log, path / "report.json")["consistent"], "report replay failed")
        review = spent(start)
        rows = report["trace"]
        output = {
            "arm": arm,
            "status": report["status"],
            "report": path.name,
            "trace": [
                {k: x[k] for k in ("role", "tree", "passed", "unknown", "cached", "decision")}
                for x in rows
            ],
            "tree": report.get("tree"),
            "solution": report["winner"] is not None,
            "residual": report.get("residual"),
            "processes": report["cost"]["test_processes"],
            "shared": report["cost"].get("shared_checks", 0),
            "confirmations": [r["passed"] for r in report["confirmations"]],
            "load": load,
            "search": elapsed,
            "audit": review,
        }
        atomic(folder / (arm + ".json"), output)
        print(arm, "audit", review, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("prepare", *ARMS))
    p.add_argument("out", type=Path)
    a = p.parse_args()
    folder = a.out.resolve()
    if a.stage == "prepare":
        prepare(folder)
    else:
        live(folder, a.stage)


if __name__ == "__main__":
    main()
