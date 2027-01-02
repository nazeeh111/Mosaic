"""Compare fixed search policies without showing the reserve to any of them.

The cache contains only observations. Each method starts from the same
two trees, pays for every query it requests and sees only those requests.
Use a new directory for a new interpreter, platform or dependency set.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import _malformed, solve

from .collective_runtime import clock, spent
from .evidence import ROOT, read, require, sha
from .partition_study import reduce
from .pcrr_controls import LOCK, controls, pairs, public, roster
from .pcrr_run import invoke
from .study import atomic, patch

BUDGET = 8
SEED = 378
BASELINES = ("reduce", "evolve", "adaptive")


def runner_id():
    return sha(
        [
            sha((ROOT / name).read_bytes())
            for name in ("pcrr_probe.py", "pcrr_run.py", "partition_driver.py", "partial_driver.py")
        ]
    )


def check(row, mapping, paths):
    if (
        "error" in row
        or row.get("skipped") != []
        or row.get("labels") != mapping
        or sorted(row.get("loaded", [])) != sorted(paths)
        or sorted(row.get("passed", {})) != sorted(mapping)
        or not mapping
        or any(type(v) is not bool for v in row["passed"].values())
        or sorted(k for k, v in row["passed"].items() if not v) != sorted(row["failed"])
    ):
        return None
    return sum(1 << i for i, name in enumerate(sorted(mapping)) if row["passed"][name])


class Search:
    def __init__(self, root, folder, common, mapping, base, donor, expected, replay):
        self.root = root
        self.folder = folder
        self.common = common
        self.mapping = mapping
        self.names = sorted(mapping)
        self.base, self.donor = base, donor
        self.a, self.b = sha(base), sha(donor)
        self.target = (1 << len(mapping)) - 1
        self.fixed = runner_id()
        self.replay = replay
        self.path = folder / self.b
        self.path.mkdir(exist_ok=True)
        self.trace = []
        self.work = []
        self.controls = {}
        self.answer = None
        self.skips = []
        self.used = set()
        for i, tree in enumerate((base, donor)):
            row, _ = self.measure(tree, "input")
            if row["passed"] is None or row["passed"] != sum(
                1 << j for j, n in enumerate(self.names) if expected[i][n]
            ):
                self.status = "public_mismatch"
            self.controls[sha(tree)] = row["passed"]
        if not hasattr(self, "status"):
            self.status = "ready"

    def measure(self, tree, role, *, profile=None, execute=invoke, version=None):
        t0 = clock()
        oid = sha(tree)
        key = sha([self.fixed, self.common, self.mapping, oid, profile, version])
        dest = self.folder / "calls" / (key + ".json")
        if not dest.exists():
            require(not self.replay, "missing measurement")
            result = execute(self.root, self.common, tree, profile)
            atomic(dest, {"identity": key, "tree": oid, "result": result})
            print(
                self.common["case"],
                role,
                oid[:8],
                result["time"],
                len(result.get("failed", [])),
                "error" in result,
                flush=True,
            )
        data = read(dest)
        require(data["tree"] == oid and data["identity"] == key, "call identity")
        r = data["result"]
        record = {
            "tree": oid,
            "call": key,
            "role": role,
            "passed": check(r, self.mapping, tree),
            "time": r["time"],
        }
        self.trace.append(record)
        self.work.append(spent(t0))
        return record, r

    def query(self, tree, why):
        """Return a bit vector. A measurement error is not a failing assertion."""
        oid = sha(tree)
        require(
            oid not in self.used and self.answer is None and len(self.used) < BUDGET,
            "duplicate or extra proposal",
        )
        row, _ = self.measure(tree, "proposal")
        row["decision"] = why
        self.used.add(oid)
        if row["passed"] == self.target:
            self.answer = oid
            delta = patch(self.base, tree)
            dest = self.path / (oid + ".patch")
            if not dest.exists() and not self.replay:
                with dest.open("xb") as out:
                    out.write(delta)
            require(dest.read_bytes() == delta, "nomination patch")
        return row["passed"]

    def baseline(self, method):
        space = Space(self.base, [self.donor])
        if method == "reduce":

            def trial(tree, why):
                if self.answer or len(self.used) >= BUDGET or len(self.skips) >= 64:
                    return None
                key = sha(tree)
                if key in self.used or key in self.controls:
                    return set()
                if _malformed(space, tree):
                    self.skips.append(key)
                    return set()
                passed = self.query(tree, why)
                return {n for i, n in enumerate(self.names) if (passed or 0) >> i & 1}

            broken = {n for i, n in enumerate(self.names) if not self.controls[self.a] >> i & 1}
            reduce(space, trial, broken)
            return

        def observe(tree, role):
            oid = sha(tree)
            if oid in self.controls:
                return {"passed": self.controls[oid]}
            return {"passed": self.query(tree, {"stage": role})}

        result = solve(
            space,
            self.names,
            observe,
            method=method,
            budget=BUDGET,
            reduce=False,
            screen_python=True,
            seed=SEED,
        )
        require(result["attempts"] == len(self.used), "unbilled proposal")
        if result["winner"] is not None:
            require(sha(space.render(result["winner"])) == self.answer, "different winner")
        self.skips.extend(r["tree"] for r in result["syntax_screen"]["skipped"])

    def run(self, method, alternative=None):
        self.trace = self.trace[:2]
        self.work.clear()
        self.used.clear()
        self.skips.clear()
        self.answer = None
        start = clock()
        extra = None
        if self.status == "ready":
            if method in BASELINES:
                self.baseline(method)
            else:
                extra = alternative(self, method)
        total = spent(start)
        planning = {k: max(0, round(total[k] - sum(row[k] for row in self.work), 6)) for k in total}
        output = self.path / (method + ".json")
        entry = {
            "base": self.a,
            "donor": self.b,
            "checks": len(self.names),
            "roster": sha(self.mapping),
            "method": method,
            "budget": BUDGET,
            "seed": SEED,
            "answer": self.answer,
            "patch": sha((self.path / (self.answer + ".patch")).read_bytes())
            if self.answer
            else None,
            "trace": self.trace,
            "syntax": self.skips,
            "status": self.status,
            "planner": read(output)["planner"] if output.exists() else planning,
            "extra": extra,
        }
        if not output.exists():
            require(not self.replay, "missing decision")
            atomic(output, entry)
        require(read(output) == json.loads(json.dumps(entry)), "changed search decision")
        print(
            self.common["case"],
            self.b[:8],
            method,
            self.status,
            len(self.used),
            len(self.skips),
            str(self.answer)[:8],
            flush=True,
        )
        return entry


def search(folder, out, key, task, methods, replay, alternative=None):
    st, root, common, programs, rows = controls(folder, key, task)
    base = programs[st["base"]]
    dest = out / key
    (dest / "calls").mkdir(parents=True, exist_ok=True)
    for oid, _, c in pairs(st, rows, task):
        if c["status"] != "reproduced":
            continue
        request, mapping, expected = public(common, c, rows[st["base"]], rows[oid])
        session = Search(root, dest, request, mapping, base, programs[oid], expected, replay)
        for method in methods:
            session.run(method, alternative)


def main(methods=BASELINES, alternative=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("keys", nargs="*")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--replay", action="store_true", help="disallow new observations")
    args = p.parse_args()
    root = args.root.resolve()
    tasks = roster(root / "data")
    keys = args.keys or sorted(LOCK)
    require(len(set(keys)) == len(keys) and set(keys) <= set(LOCK), "keys")
    with concurrent.futures.ProcessPoolExecutor(args.jobs) as jobs:
        pending = [
            jobs.submit(
                search, root, args.output.resolve(), k, tasks[k], methods, args.replay, alternative
            )
            for k in keys
        ]
        for task in pending:
            task.result()


if __name__ == "__main__":
    main()
