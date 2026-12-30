"""Measure cold-start search on pinned code. Grade only a completed choice record."""

from __future__ import annotations

import argparse
import itertools
import random
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from mosaic import conjunctions, interactions
from mosaic.edits import Space, bits
from mosaic.engine import solve

from .evidence import ROOT, read, require, sha
from .kernels import MANIFEST, Kernel, flip
from .learned_order_inputs import PINS, Transfer
from .relation_study import spent, timer
from .study import atomic
from .verify_fresh import RESULTS, read_gz, write

# Shared fixtures and workload families, with fresh seeds for all four strata.
COHORTS = {
    "local": (398001, 12),
    "pairs": (399001, 12),
    "triples": (400001, 12),
    "missing": (401001, 4),
}
ARMS = (
    "rescue",
    "earlier",
    "adaptive",
    "evolve",
    "whole",
    "paired",
    "pairs-only",
    "random-rows",
    "no-sharing",
    "mapped",
)
BUDGET = 24
PUBLIC = RESULTS / "interactions-search.json.gz"
GRADE = RESULTS / "interactions-grade.json.gz"


def prepare(pool, cohort, seed):
    """Build two incomplete migrations. Each batch trades one error for another."""
    rng = random.Random(seed)
    width = {"local": 1, "pairs": 2, "triples": 3, "missing": 3}[cohort]
    n = 12 if width == 1 else 18
    functions = rng.sample(pool, n)
    order = list(range(n))
    rng.shuffle(order)
    groups = [order[i : i + width] for i in range(0, n, width)]
    base = {}
    attempts = [{}, {}]
    for index, group in enumerate(groups):
        replace = rng.randrange(1, (1 << width) - 1) if width > 1 else 1
        for pos, j in enumerate(group):
            f = functions[j]
            site, other = rng.sample(f.sites, 2)
            broken = flip(f.text, site)
            if width == 1:
                old, new = broken, flip(f.text, other)
            else:
                old, new = (broken, f.text) if replace & (1 << pos) else (f.text, broken)
            if cohort == "missing" and index == 0 and pos == (replace & -replace).bit_length() - 1:
                new = old
            name = f"u{j:02d}.py"
            base[name] = old
            for worker, tree in enumerate(attempts):
                tree[name] = new if worker == index % 2 else old
    return functions, groups, base, attempts


def random_rows(seed):
    rng = random.Random(seed)

    def schedule(axes):
        full = sum(axes)
        yield full
        for _ in range(interactions.columns(len(axes))[-1].bit_length()):
            m = sum(b for b in axes if rng.getrandbits(1))
            yield m
            yield full ^ m

    return schedule


def mapped(groups):
    """Supply the real partition of files. No knowledge of which edits to keep."""

    def propose(exp, space, rows, unknown, seen, target):
        trial = 0
        for i, indices in enumerate(groups):
            group = sum(space.paths[f"u{j:02d}.py"] for j in indices)
            known = {mask & group for mask in rows}
            positive = next((m & group for m, v in rows.items() if v & (1 << i)), None)
            if positive is None:
                choices = [
                    sum(c)
                    for k in range(group.bit_count() + 1)
                    for c in itertools.combinations(bits(group), k)
                ]
                positive = next((m for m in choices if m not in known), None)
            if positive is None:
                return None
            trial |= positive
        if trial not in seen and space.valid(trial):
            return trial, {"arm": "mapped"}
        return None

    return propose


def run_arm(data, seed, arm, programs, *, replay=False):
    functions, groups, base, attempts = data
    names = [f"q{i}" for i in range(len(groups))]
    calls = []

    def observe(tree, role):
        key = sha(tree)
        if not replay:
            measured = [f.measure(tree[f"u{j:02d}.py"]) for j, f in enumerate(functions)]
            record = {
                "checks": measured,
                "score": sum(
                    1 << i
                    for i, group in enumerate(groups)
                    if all(measured[j] == (1 << 48) - 1 for j in group)
                ),
            }
            require(programs.setdefault(key, record) == record, "unstable public answer")
        calls.append(key)
        return {"passed": programs[key]["score"]}

    begin = timer()
    space = Space(base, attempts)
    require(
        len(space.items)
        == (
            24
            if len(functions) == 12
            else sum(any(a[k] != base[k] for a in attempts) for k in base)
        ),
        "unexpected edit count",
    )
    method = arm if arm in ("adaptive", "evolve", "whole", "paired") else "separate"
    with ExitStack() as context:
        if arm == "mapped":
            context.enter_context(patch.object(interactions.Experiment, "propose", mapped(groups)))
        if arm == "pairs-only":
            context.enter_context(patch.object(interactions, "split", return_value=None))
        if arm == "random-rows":
            context.enter_context(patch.object(interactions, "schedule", random_rows(seed)))
        if arm == "no-sharing":
            context.enter_context(
                patch.object(conjunctions, "propagate", lambda ops, f: (0, 0, f) if f else None)
            )
        out = solve(
            space,
            names,
            observe,
            budget=BUDGET,
            method=method,
            seed=seed,
            interactions=method == "separate" and arm != "earlier",
        )
    duration = spent(begin)
    trace = out["trace"]
    require(calls == [r["tree"] for r in trace], "measurement drift")
    require(
        len(trace) == 3 + out["attempts"] and not any(t["passed"] for t in trace[:3]),
        "initial grades",
    )
    winner = sha(space.render(out["winner"])) if out["winner"] is not None else None
    return {
        "chain": [[r["mask"], r["tree"], r["decision"].get("arm")] for r in trace],
        "winner": winner,
        "status": out["status"],
        "cost": duration,
    }


def search(data, seed):
    programs = {}
    order = list(ARMS)
    random.Random(seed).shuffle(order)
    results = {arm: run_arm(data, seed, arm, programs) for arm in order}
    return {
        "functions": [f.name for f in data[0]],
        "groups": data[1],
        "inputs": [sha(data[2]), *map(sha, data[3])],
        "arms": results,
        "programs": programs,
    }


def grade(data, seed, public):
    functions, groups, base, attempts = data
    require(
        public["functions"] == [f.name for f in functions] and public["groups"] == groups,
        "different functions",
    )
    require(public["inputs"] == [sha(base), *map(sha, attempts)], "input drift")
    space = Space(base, attempts)
    nominees = {sha(m): m for m in [base, *attempts]}
    for arm in ARMS:
        again = run_arm(data, seed, arm, public["programs"], replay=True)
        row = public["arms"][arm]
        require(all(again[k] == row[k] for k in ("chain", "winner", "status")), "decision drift")
        if key := row["winner"]:
            tree = space.render(row["chain"][-1][0])
            require(sha(tree) == key, "wrong tree")
            nominees[key] = tree
    original = sha({f"u{j:02d}.py": f.text for j, f in enumerate(functions)})
    results = {}
    for key, tree in nominees.items():
        begin = timer()
        # Compile and evaluate each candidate again independently on both passes.
        tests = [
            [f.measure(tree[f"u{j:02d}.py"], private=True) for j, f in enumerate(functions)]
            for _ in range(2)
        ]
        results[key] = {"tests": tests, "cost": spent(begin)}
    return {"original": original, "results": results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("search", "grade"))
    p.add_argument("folder", type=Path)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    check = a.stage == "grade"
    prior = read_gz(a.public) if check else None
    folder = a.folder / a.stage
    folder.mkdir(parents=True, exist_ok=True)
    pin = {
        "budget": BUDGET,
        "python": sys.version.split()[0],
        "arms": list(ARMS),
        "cohorts": {k: list(v) for k, v in COHORTS.items()},
        "files": {
            name: sha((ROOT.parent / name).read_bytes())
            for name in (
                "bench/interaction_study.py",
                "bench/kernels.py",
                "bench/kernels.json",
                "bench/learned_order_inputs.py",
                "bench/learned_order_inputs.json",
                "mosaic/interactions.py",
                "mosaic/conjunctions.py",
                "mosaic/engine.py",
                "mosaic/search.py",
                "mosaic/edits.py",
                "mosaic/separation.py",
            )
        },
    }
    if check:
        require(prior["pin"] == pin and prior["public"] is None, "different search")
    meta = folder / "settings.json"
    settings = {"pin": pin, "public": sha(prior) if check else None}
    if not meta.exists():
        atomic(meta, settings)
    require(read(meta) == settings, "different plan")
    start = timer()
    pool = [Transfer(n, grade=check) for n in PINS] + [Kernel(n) for n in read(MANIFEST)]
    setup = spent(start)
    rows = {}
    for cohort, (first, count) in COHORTS.items():
        for seed in range(first, first + count):
            key = f"{cohort}-{seed}"
            path = folder / (key + ".json")
            if not path.exists():
                start = timer()
                data = prepare(pool, cohort, seed)
                creation = spent(start)
                row = grade(data, seed, prior["rows"][key]) if check else search(data, seed)
                atomic(path, {**row, "setup": creation})
            rows[key] = read(path)
            print(
                key,
                {
                    k: len(r["chain"]) - 3
                    for k, r in rows[key].get("arms", {}).items()
                    if r["winner"]
                },
                flush=True,
            )
    result = {**settings, "setup": setup, "rows": rows}
    write(a.out or (GRADE if check else a.public), result)
    print(sha(result))


if __name__ == "__main__":
    main()
