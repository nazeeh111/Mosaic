"""Controlled transfer trial. Public choices and reserved grading run in separate stages."""

from __future__ import annotations

import argparse
import itertools
import random
from pathlib import Path
from unittest.mock import patch

from mosaic.edits import Space, bits
from mosaic.engine import solve

from .evidence import ROOT, read, require, sha
from .kernels import flip, walk
from .learned_order_inputs import PINS, Transfer
from .relation_study import spent, timer
from .study import atomic
from .verify_fresh import RESULTS, read_gz, write

SEEDS = {"development": 378001, "transfer": 381001}
ARMS = (
    "copy",
    "indexed",
    "whole",
    "paired",
    "additive",
    "adaptive",
    "join",
    "scoped",
    "automatic",
    "dense-adaptive",
    "dense-automatic",
)
CAP = 4
FULL = (1 << 48) - 1
PUBLIC = RESULTS / "separation-search.json.gz"
GRADE = RESULTS / "separation-grade.json.gz"


def generate(ks, seed, depth):
    rng = random.Random(seed)
    files = list(ks)
    rng.shuffle(files)
    checks = list(ks)
    rng.shuffle(checks)
    paths = {n: f"part_{i}.py" for i, n in enumerate(files)}
    order = [paths[n] for n in checks]
    base = {}
    for name, k in ks.items():
        value = k.text
        for site in rng.sample(k.sites, depth):
            value = flip(value, site)
        base[paths[name]] = value
    trace = []
    for agent in range(4):
        work = list(ks)
        rng.shuffle(work)
        tree = base.copy()
        for name in work:
            k = ks[name]
            path = paths[name]
            for v in walk(base[path], k.sites, agent, rng.randrange(1 << 31), k.measure):
                tree[path] = v
                trace.append((agent, tree.copy()))
    return base, order, [ks[n] for n in checks], trace


def indexed(space, group, versions):
    choices = list(bits(group))
    for bit in choices:
        if bit not in versions:
            return bit
    for a, b in itertools.combinations(choices[:32], 2):
        if not space.conflicts[a] & b and a | b not in versions:
            return a | b
    return None


def columns(answers, dense):
    if dense:
        return sum(v << (48 * i) for i, v in enumerate(answers))
    return sum(int(v == FULL) << i for i, v in enumerate(answers)) | (
        int(all(v & 1 for v in answers)) << len(answers)
    )


class Replay:
    def __init__(self, ks, seed, depth):
        start = timer()
        base, self.order, self.modules, trace = generate(ks, seed, depth)
        self.inputs = {sha(base): base, **{sha(t): t for _, t in trace}}
        self.trees = dict(self.inputs)
        self.cache = [{} for _ in self.order]
        self.programs = {}
        self.seed = seed
        self.depth = depth
        self.visits = sha([(a, sha(t)) for a, t in trace])
        self.generation = spent(start)
        self.target = (1 << (len(self.order) + 1)) - 1

    def query(self, tree):
        key = sha(tree)
        if key not in self.programs:
            self.trees[key] = tree
            values = []
            versions = []
            for path, k, cache in zip(self.order, self.modules, self.cache, strict=True):
                text = tree[path]
                h = sha(text.encode())
                if h not in cache:
                    start = timer()
                    try:
                        mask = k.measure(text)
                    except SyntaxError:
                        mask = 0
                    cache[h] = {"mask": mask, **spent(start)}
                versions.append(h)
                values.append(cache[h]["mask"])
            self.programs[key] = {
                "files": versions,
                "score": columns(values, False),
                "dense": columns(values, True),
            }
        return key

    def choose(self, arm):
        dense = arm.startswith("dense-")
        strategy = arm.removeprefix("dense-")
        names = [f"test{i}" for i in range(48 * len(self.order) if dense else len(self.order) + 1)]
        isolated = (
            {names[i]: [p] for i, p in enumerate(self.order)}
            if arm in ("join", "scoped", "indexed")
            else None
        )
        trials = []
        waits = {"seconds": 0.0, "cpu": 0.0}

        def visit(tree, role):
            start = timer()
            key = self.query(tree)
            trials.append(key)
            for k, v in spent(start).items():
                waits[k] += v
            return {"passed": self.programs[key]["dense" if dense else "score"]}

        begin = timer()
        initial = list(self.inputs)
        if strategy == "copy":
            trials.extend(initial)
            parts = {}
            for i, path in enumerate(self.order):
                source = next((t for t in initial if self.programs[t]["score"] & (1 << i)), None)
                if source is None:
                    break
                parts[path] = self.inputs[source][path]
            if len(parts) == len(self.order) and sha(parts) not in self.inputs:
                visit(parts, "search")
        else:
            space = Space(self.inputs[initial[0]], list(self.inputs.values())[1:])
            method = (
                "separate"
                if strategy in ("scoped", "automatic", "indexed")
                else "adaptive"
                if strategy == "join"
                else strategy
            )
            if arm == "indexed":
                with patch("mosaic.separation._trial", indexed):
                    solve(
                        space,
                        names,
                        visit,
                        budget=CAP,
                        method=method,
                        seed=self.seed,
                        isolate=isolated,
                    )
            else:
                solve(
                    space, names, visit, budget=CAP, method=method, seed=self.seed, isolate=isolated
                )
        timing = {k: max(0, v - waits[k]) for k, v in spent(begin).items()}
        require(
            trials[: len(initial)] == initial
            and len(trials) == len(set(trials)) <= len(initial) + CAP,
            "query accounting",
        )
        hits = [key for key in trials if self.programs[key]["score"] == self.target]
        require(not hits or hits == trials[-1:], "continued after success")
        return {
            "trials": trials[len(initial) :],
            "winner": hits[0] if hits else None,
            "planning": timing,
        }

    def public(self):
        initial = [self.query(t) for t in self.inputs.values()]
        selected = next(
            (key for key in initial if self.programs[key]["score"] == self.target), None
        )
        arms = {} if selected else {name: self.choose(name) for name in ARMS}
        return {
            "seed": self.seed,
            "depth": self.depth,
            "generation": self.generation,
            "visits": self.visits,
            "order": self.order,
            "modules": [k.name for k in self.modules],
            "inputs": initial,
            "selected": selected,
            "arms": arms,
            "programs": self.programs,
            "cache": self.cache,
        }

    def grade(self, record):
        start = timer()
        require(
            record["inputs"] == list(self.inputs) and record["visits"] == self.visits,
            "changed inputs",
        )
        require(
            record["order"] == self.order and record["modules"] == [k.name for k in self.modules],
            "changed assignment",
        )
        # Replay the policies using exactly the recorded public observations.
        for cache, prior in zip(self.cache, record["cache"], strict=True):
            cache.update(prior)
        for t in self.inputs.values():
            self.query(t)
        for name, r in record["arms"].items():
            step = self.choose(name)
            require(
                step["trials"] == r["trials"] and step["winner"] == r["winner"],
                "different decisions",
            )
        require(record["programs"] == self.programs, "program drift")
        replay = spent(start)
        start = timer()
        space = Space(next(iter(self.inputs.values())), list(self.inputs.values())[1:])
        missing = []
        for path, k in zip(self.order, self.modules, strict=True):
            expected = k.text
            if any(t[path] == expected for t in self.inputs.values()):
                continue
            candidates = list(bits(space.paths[path]))
            available = any(
                space.valid(sum(combo)) and space.render(sum(combo))[path] == expected
                for size in range(self.depth + 1)
                for combo in itertools.combinations(candidates, size)
            )
            missing.append([k.name, available])
        diagnostic = spent(start)
        winners = {r["winner"] for r in record["arms"].values()} | {record["selected"]}
        checks = {}
        for key in sorted(winners - {None}):
            t = self.trees[key]
            require(sha(t) == key, "changed grade tree")
            start = timer()
            results = [
                k.measure(t[p], private=True) for p, k in zip(self.order, self.modules, strict=True)
            ]
            checks[key] = {"answers": results, "cost": spent(start)}
        return {
            "checks": checks,
            "missing": missing,
            "replay": replay,
            "generation": self.generation,
            "diagnostic": diagnostic,
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("search", "grade"))
    p.add_argument("folder", type=Path)
    p.add_argument("--public", type=Path, default=PUBLIC)
    a = p.parse_args()
    root = a.folder / a.stage
    root.mkdir(exist_ok=True, parents=True)
    grading = a.stage == "grade"
    prior = read_gz(a.public) if grading else None
    start = timer()
    modules = {n: Transfer(n, grade=grading) for n in PINS}
    setup = spent(start)
    cfg = {
        "stage": a.stage,
        "seeds": SEEDS,
        "public": sha(prior) if grading else None,
        "files": {
            f: sha((ROOT.parent / f).read_bytes())
            for f in (
                "mosaic/engine.py",
                "mosaic/separation.py",
                "mosaic/edits.py",
                "mosaic/search.py",
                "bench/separation.py",
                "bench/kernels.py",
                "bench/learned_order_inputs.py",
                "bench/learned_order_inputs.json",
            )
        },
    }
    if not (root / "pin.json").exists():
        atomic(root / "pin.json", {"plan": cfg, "setup": setup})
    pin = read(root / "pin.json")
    require(pin["plan"] == cfg, "different experiment")
    rows = {}
    for cohort, first in SEEDS.items():
        for depth, seed in itertools.product((1, 2), range(first, first + 12)):
            key = f"{cohort}-{depth}-{seed}"
            f = root / (key + ".json")
            if not f.exists():
                start = timer()
                job = Replay(modules, seed, depth)
                item = job.grade(prior["rows"][key]) if grading else job.public()
                atomic(f, {**item, "charge": spent(start)})
            rec = read(f)
            if not grading:
                require(rec["seed"] == seed and rec["depth"] == depth, "task drift")
            rows[key] = rec
            print(key, round(rec["charge"]["seconds"], 2), flush=True)
    result = {"pin": pin, "rows": rows}
    dest = a.folder / (GRADE.name if grading else PUBLIC.name)
    if not dest.exists():
        write(dest, result)
    require(read_gz(dest) == result, "different packed artifact")
    print(dest.name, sha(result))


if __name__ == "__main__":
    main()
