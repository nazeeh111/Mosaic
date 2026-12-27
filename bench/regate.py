"""Revalidate a sealed transfer decision after a native grader repair.

The frozen search must ask exactly the same questions in exactly the same
order and nominate byte-identical answers. Reuse no oracle observations.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from mosaic.workspace import digest

from .native import HERE, checkout
from .sources import DATA, build_pool, candidates, manifest, prepare
from .study import Measurements, atomic


class Replay(Measurements):
    def __init__(self, case, folder, prior):
        super().__init__(case, folder)
        self.prior = prior

    def observe(self, root, tree, stage):
        if stage != "probe":
            return super().observe(root, tree, stage)
        key = digest(tree)
        row = json.loads((self.prior / f"probe-{key}.json").read_bytes())
        if row["tree"] != key or row["stage"] != "probe":
            raise ValueError("observation mismatch")
        self.trees[key] = tree
        self.probes[key] = row
        return row


def regrade(prior, folder):
    start = time.perf_counter()
    old = json.loads((prior / "identity.json").read_bytes())
    methods = json.loads((prior / "sealed.json").read_bytes())
    case = old["case"]
    lock = manifest()
    prepare(lock, case)
    engine = {p.name: digest(p.read_bytes()) for p in sorted((HERE.parent / "mosaic").glob("*.py"))}
    if (
        old["engine"] != engine
        or old["task"] != lock["tasks"][case]
        or old["submissions"] != lock["submissions"]
        or old["policy"] is not None
        or old["probes"] != digest((HERE / "probes.py").read_bytes())
        or old["native"] != digest((HERE / "native.py").read_bytes())
        or old["methods"] != [m["method"] for m in methods]
    ):
        raise ValueError("use the exact frozen version except for the grader")
    identity = {
        **old,
        "prior": digest(old),
        "sealed": digest(methods),
        "oracle": digest((HERE / "oracle.py").read_bytes()),
    }
    folder.mkdir(parents=True, exist_ok=True)
    pin = folder / "identity.json"
    if pin.exists() and json.loads(pin.read_bytes()) != identity:
        raise ValueError("identity drift, choose a fresh output")
    atomic(pin, identity)
    pool = candidates(lock, [case])[case]
    with checkout(case, tests=False) as root:
        base, inputs = build_pool(case, root, pool)
        measure = Replay(case, folder, prior)
        measure.base = base
        for sealed in methods:
            row = measure.search(
                root, inputs, sealed["method"], old["budget"], old["seed"], reduce=old["reduce"]
            )
            for k in ("planner_seconds", "seconds"):
                row[k] = sealed[k]
            if sealed != json.loads(json.dumps(row)):
                raise ValueError("replay differs for " + sealed["method"])
    atomic(folder / "sealed.json", methods)
    print(case, "sealed", len(methods), "strategies", len(measure.probes), "probe rows", flush=True)
    failed = measure.audit(inputs, methods)
    result = {
        "instance": old["task"]["id"],
        "identity": digest(identity),
        "methods": methods,
        "pool": pool,
        "base": digest(base),
        "all_inputs_failed": failed,
        "probes": measure.probes,
        "tests": measure.tests,
        "elapsed": time.perf_counter() - start,
    }
    atomic(folder / "result.json", result)
    print(case, "accepted", [m["method"] for m in methods if m["accepted"]], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sealed", type=Path)
    parser.add_argument("--out", type=Path, default=DATA / "regate")
    args = parser.parse_args()
    regrade(args.sealed, args.out / args.sealed.name)
