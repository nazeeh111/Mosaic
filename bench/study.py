"""Paired, offline historical study. Each distinct tree is measured once per stage.

Search costs charge every method the observed cost of all its queries, even for
shared trees. Independent test outcomes are read only after all proposals close.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import time
from pathlib import Path

from mosaic.edits import Space, bits
from mosaic.engine import solve
from mosaic.search import METHODS
from mosaic.workspace import _diff, canonical, digest

from .native import HERE, apply_bytes, checkout, read, run
from .probes import NAMES
from .sources import CASES, DATA, HISTORICAL, build_pool, candidates, manifest, prepare


def patch(base, tree):
    return "".join(
        line
        for path, old in sorted(base.items())
        if tree[path] != old
        for line in _diff(path, old, tree[path], False)
    ).encode()


def atomic(out, value):
    tmp = out.with_suffix(".part")
    tmp.write_text(canonical(value) + "\n")
    tmp.replace(out)


class Measurements:
    def __init__(self, case, folder):
        self.case = case
        self.folder = folder
        self.trees = {}
        self.probes = {}
        self.tests = {}

    def observe(self, root, tree, stage):
        key = digest(tree)
        self.trees[key] = tree
        storage = self.probes if stage == "probe" else self.tests
        if key in storage:
            return storage[key]
        path = self.folder / f"{stage}-{key}.json"
        if path.exists():
            record = json.loads(path.read_text())
            if record["tree"] != key or record["stage"] != stage:
                raise ValueError("measurement identity mismatch")
        else:
            if read(root, self.case) != self.base:
                raise ValueError("input drift before replay")
            changes = patch(self.base, tree)
            try:
                if changes:
                    apply_bytes(root, changes)
                if read(root, self.case) != tree:
                    raise ValueError("Git patch does not reproduce the proposed tree")
                record = run(self.case, root, stage)
                if read(root, self.case) != tree:
                    raise ValueError("source modified by checker")
            finally:
                for name, text in self.base.items():
                    (root / name).write_bytes(text.encode())
            record.update(tree=key, stage=stage, patch=digest(changes))
            if "error" in record:
                raise ValueError(f"{stage} failed on {key}: {record['error'][-700:]}")
            atomic(path, record)
        storage[key] = record
        return record

    def search(
        self, root, inputs, method, budget, seed, policy=None, reduce=False, *, propagate=False
    ):
        elapsed_checks = 0.0

        def measure(tree, role):
            nonlocal elapsed_checks
            start = time.perf_counter()
            rec = self.observe(root, tree, "probe")
            elapsed_checks += time.perf_counter() - start
            return {"passed": rec["bits"], "duration": rec["seconds"], "cpu": rec["cpu"]}

        start = time.perf_counter()
        space = Space(
            self.base, list(inputs.values()), expand=method != "no-inverse", propagate=propagate
        )
        algorithm = "adaptive" if method in ("no-inverse", "trained") else method
        result = solve(
            space,
            NAMES[self.case],
            measure,
            budget=budget,
            method=algorithm,
            seed=seed,
            policy=policy["order"] if method == "trained" else None,
            reduce=reduce,
        )
        planner_seconds = time.perf_counter() - start - elapsed_checks
        winner = result["winner"]
        key = digest(space.render(winner)) if winner is not None else None
        sources = {}
        if winner is not None:
            origins = space.inputs(winner)
            for b in bits(origins):
                sources[str(b)] = [name for name, m in zip(inputs, space.originals) if m & b]
            result["cross_run_required"] = not any(
                (m & origins) == origins for m in space.originals
            )
            result["inversions"] = sum(1 for b in bits(winner) if b in space.recipes)
        result.update(
            method=method,
            seed=seed,
            budget=budget,
            planner_seconds=planner_seconds,
            solution=key,
            donors=sources,
            atoms=len(space.items),
            calls=len(result["trace"]),
            seconds=sum(r["duration"] for r in result["trace"]) + planner_seconds,
            cpu=sum(r["cpu"] for r in result["trace"]),
        )
        # solve elapsed includes variable amounts of cache hits, not a fair cost.
        result.pop("elapsed")
        return result

    def audit(self, inputs, methods):
        # Run this stage after all methods have sealed an answer, including
        # failed searches. A failed independent check is not a second chance.
        with checkout(self.case, tests=True) as root:
            negative = self.observe(root, self.base, "oracle")
            if negative["passed"]:
                raise ValueError("negative control passed")
            for tree in inputs.values():
                self.observe(root, tree, "oracle")
        targets = sorted({r["solution"] for r in methods if r["solution"]})
        for key in targets:
            with checkout(self.case, tests=True) as root:
                rec = self.observe(root, self.trees[key], "oracle")
                if rec["passed"]:
                    self.folder.joinpath(f"{key}.patch").write_bytes(
                        patch(self.base, self.trees[key])
                    )
            if rec["passed"]:
                with checkout(self.case, tests=True) as root:
                    changes = patch(self.base, self.trees[key])
                    apply_bytes(root, changes)
                    if read(root, self.case) != self.trees[key]:
                        raise ValueError("repeat checkout mismatch")
                    repeat = run(self.case, root, "oracle")
                    rec["repeat"] = {k: v for k, v in repeat.items() if k != "tail"}
                    if not repeat.get("passed"):
                        raise ValueError("independent gate unstable")
        return self.charge(inputs, methods)

    def charge(self, inputs, methods):
        """Derive costs and novelty for the specific pool available to each method."""
        all_failed = all(not self.tests[digest(t)]["passed"] for t in inputs.values())
        for result in methods:
            key = result["solution"]
            result["accepted"] = bool(key and self.tests[key]["passed"])
            result["novel"] = bool(
                all_failed
                and result["status"] == "recovered"
                and result["accepted"]
                and key not in {digest(t) for t in inputs.values()}
            )
            gate = [
                self.tests[k]
                for k in sorted({digest(self.base), *(digest(t) for t in inputs.values())})
            ]
            if key and key not in {g["tree"] for g in gate}:
                gate.append(self.tests[key])
            if key and "repeat" in self.tests[key]:
                gate.append(self.tests[key]["repeat"])
            result["audit_seconds"] = sum(r["seconds"] for r in gate)
            result["audited_cpu"] = result["cpu"] + sum(r["cpu"] for r in gate)
            result["model_calls"] = 0
            result["total_agent_usd"] = None
        return all_failed


def study(case, pool, args):
    lock = manifest()
    prepare(lock, case)
    control = json.loads((DATA / "controls" / f"{case}.json").read_text())
    if not control["eligible"]:
        raise ValueError(f"calibration failed for {case}")
    policy = json.loads(args.policy.read_text()) if args.policy else None
    if policy and lock["tasks"][case]["id"] in policy["tasks"]:
        raise ValueError("training case used as test")
    folder = args.output / case
    folder.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    measures = Measurements(case, folder)
    identity = {
        "case": case,
        "task": lock["tasks"][case],
        "submissions": lock["submissions"],
        "probes": digest((HERE / "probes.py").read_bytes()),
        "oracle": digest((HERE / "oracle.py").read_bytes()),
        "native": digest((HERE / "native.py").read_bytes()),
        "engine": {
            p.name: digest(p.read_bytes()) for p in sorted((HERE.parent / "mosaic").glob("*.py"))
        },
        "policy": policy,
        "budget": args.budget,
        "seed": args.seed,
        "methods": args.methods,
        "reduce": args.reduce,
    }
    pin = folder / "identity.json"
    if pin.exists() and json.loads(pin.read_text()) != identity:
        raise ValueError("new experiment requires a separate output directory")
    atomic(pin, identity)
    with checkout(case, tests=False) as root:
        measures.base, inputs = build_pool(case, root, pool)
        if not inputs or digest(measures.base) != control["base"]:
            raise ValueError("no inputs or wrong base")
        print(case, "pool", len(inputs), len(set(map(digest, inputs.values()))), flush=True)
        methods = []
        for method in args.methods:
            r = measures.search(root, inputs, method, args.budget, args.seed, policy, args.reduce)
            methods.append(r)
            print(
                case,
                method,
                r["status"],
                r["attempts"],
                r["solution"] and r["solution"][:10],
                flush=True,
            )
        atomic(folder / "sealed.json", methods)
    all_failed = measures.audit(inputs, methods)
    report = {
        "instance": identity["task"]["id"],
        "identity": digest(identity),
        "methods": methods,
        "pool": pool,
        "base": control["base"],
        "all_inputs_failed": all_failed,
        "probes": measures.probes,
        "tests": measures.tests,
        "elapsed": time.perf_counter() - started,
    }
    atomic(folder / "result.json", report)
    print(case, "verified", all_failed, [r["method"] for r in methods if r["accepted"]], flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cases", nargs="*")
    p.add_argument("--output", type=Path, default=DATA / "historical")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--reduce", action="store_true", help="spend unused budget on deletion checks")
    p.add_argument("--budget", type=int, default=12)
    p.add_argument("--seed", type=int, default=378)
    p.add_argument(
        "--methods",
        nargs="+",
        choices=[*METHODS, "no-inverse", "trained"],
        default=[*METHODS, "no-inverse"],
    )
    p.add_argument("--policy", type=Path)
    args = p.parse_args()
    cases = args.cases or list(HISTORICAL)
    if len(set(cases)) != len(cases) or any(c not in CASES for c in cases):
        p.error("expected unique case numbers")
    if "trained" in args.methods and not args.policy:
        p.error("trained needs --policy")
    pools = candidates(manifest(), cases)
    with concurrent.futures.ProcessPoolExecutor(args.jobs) as workers:
        jobs = [workers.submit(study, case, pools[case], args) for case in cases]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
