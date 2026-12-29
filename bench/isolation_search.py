"""Compare the first new proposal on 36 overlapping multi-module tasks."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve

from .evidence import ROOT, read, require, sha
from .isolation_trial import NAMES, SEED, generate, kernels
from .promotion_search import pinned
from .relation_study import spent, timer
from .study import atomic
from .verify_fresh import RESULTS, read_gz, write

ARMS = ("select", "adaptive", "paired", "greedy", "whole", "random", "additive", "join", "file")
SIZES = (3, 6, 12)
SEEDS = range(SEED, SEED + 12)
PUBLIC = RESULTS / "isolation-search.json.gz"
PRIVATE = RESULTS / "isolation-checks.json.gz"


def order():
    return [f"{n}-{seed}" for n in SIZES for seed in SEEDS]


def observe(modules, tree, private, cache):
    index = []
    for name, k in modules.items():
        text = tree[name + ".py"]
        key = sha(text.encode())
        files = cache.setdefault(name, {})
        if key not in files:
            start = timer()
            value = k.measure(text, private=private)
            files[key] = {"mask": value, **spent(start)}
        index.append(key)
    return index


def public_bits(modules, index, cache):
    result = 0
    joint = True
    for i, (name, h) in enumerate(zip(modules, index, strict=True)):
        value = cache[name][h]["mask"]
        result |= int(value == (1 << 48) - 1) << i
        joint = joint and bool(value & 1)
    return result | (int(joint) << len(modules))


def first_files(modules, initial, measure):
    result = {}
    for i, name in enumerate(modules):
        path = name + ".py"
        source = next((t for t in initial if measure(t, "input")["passed"] & (1 << i)), None)
        if source is None:
            return None
        result[path] = source[path]
    return result


def trial(modules, seed):
    now = timer()
    base, visits = generate(modules, seed)
    source = {sha(base): base, **{sha(tree): tree for _, tree in visits}}
    initial = list(source.values())
    generation = spent(now)
    names = [*modules, "joint"]
    local = {n: [n + ".py"] for n in modules}
    target = (1 << len(names)) - 1
    answers = {}
    cache = {}
    measured = Counter()

    def measure(tree, role):
        k = sha(tree)
        if k not in answers:
            start = timer()
            index = observe(modules, tree, False, cache)
            answers[k] = {"files": index, "bits": public_bits(modules, index, cache)}
            measured.update(spent(start))
            source[k] = tree
        return {"passed": answers[k]["bits"]}

    initial_ids = list(source)
    controls = [measure(t, "input")["passed"] for t in initial]
    require(target != controls[0], "non-failing base")
    selected = next((k for k in initial_ids if answers[k]["bits"] == target), None)
    decisions = {}
    for arm in ARMS:
        before = measured.copy()
        start = timer()
        if arm == "file":
            order = list(initial_ids)
            winner = selected
            if not winner:
                candidate = first_files(modules, initial, measure)
                if candidate is not None and sha(candidate) not in initial_ids:
                    order.append(sha(candidate))
                    if measure(candidate, "search")["passed"] == target:
                        winner = order[-1]
            decision = "copy"
        else:
            space = Space(base, initial[1:])
            method = "adaptive" if arm in {"select", "join"} else arm
            result = solve(
                space,
                names,
                measure,
                method=method,
                budget=0 if arm == "select" else 1,
                seed=seed,
                isolate=local if arm == "join" else None,
            )
            order = [r["tree"] for r in result["trace"]]
            winner = sha(space.render(result["winner"])) if result["winner"] is not None else None
            decision = result["trace"][-1]["decision"].get("arm", "none")
        charge = spent(start)
        for field in charge:
            charge[field] -= measured[field] - before[field]
        require(
            order[: len(initial_ids)] == initial_ids and len(order) <= len(initial_ids) + 1,
            "inputs changed",
        )
        decisions[arm] = {
            "proposed": order[-1] if len(order) > len(initial_ids) else None,
            "winner": winner,
            "arm": decision,
            "planning": charge,
        }
    return {
        "seed": seed,
        "modules": list(modules),
        "base": initial_ids[0],
        "visits": [[a, sha(t)] for a, t in visits],
        "inputs": initial_ids,
        "answers": answers,
        "cache": cache,
        "decisions": decisions,
        "generation": generation,
        "measurement": measured,
    }, source


def run(folder):
    folder.mkdir(parents=True, exist_ok=True)
    now = timer()
    all_modules = kernels()
    drivers = {
        name: sha((ROOT / name).read_bytes())
        for name in (
            "isolation_search.py",
            "isolation_trial.py",
            "kernels.py",
            "kernels.json",
            "../mosaic/engine.py",
            "../mosaic/edits.py",
            "../mosaic/search.py",
            "../mosaic/factors.py",
        )
    }
    pinned(folder / "drivers.json", drivers)
    if not (folder / "setup.json").exists():
        atomic(folder / "setup.json", spent(now))
    results = {}
    for label in order():
        count, seed = map(int, label.split("-"))
        file = folder / (label + ".json")
        sources = folder / (label + ".sources.json")
        if not file.exists():
            modules = {name: all_modules[name] for name in NAMES[:count]}
            start = timer()
            row, trees = trial(modules, seed)
            row["total"] = spent(start)
            nominated = {d["winner"] for d in row["decisions"].values()} - {None}
            atomic(sources, {k: trees[k] for k in nominated})
            atomic(file, row)
        row = read(file)
        results[label] = row
        print(
            label,
            len(row["inputs"]),
            [a for a, v in row["decisions"].items() if v["winner"]],
            round(row["total"]["seconds"], 2),
            flush=True,
        )
    record = {"drivers": drivers, "setup": read(folder / "setup.json"), "rows": results}
    write(folder / PUBLIC.name, record)


def grade(folder):
    start = timer()
    public = read_gz(PUBLIC)
    require(sha(public) == sha(read_gz(folder / PUBLIC.name)), "changed nominations")
    all_modules = kernels()
    setups = spent(start)
    rows = {}
    for label, record in public["rows"].items():
        start = timer()
        modules = {name: all_modules[name] for name in record["modules"]}
        base, visits = generate(modules, record["seed"])
        require(
            sha(base) == record["base"] and [[a, sha(t)] for a, t in visits] == record["visits"],
            "different workers",
        )
        trees = {sha(base): base, **{sha(t): t for a, t in visits}}
        nominated = read(folder / (label + ".sources.json"))
        require(
            nominated.keys() == {r["winner"] for r in record["decisions"].values()} - {None},
            "nomination set changed",
        )
        trees.update(nominated)
        cache = {}
        for key, tree in trees.items():
            require(
                key == sha(tree)
                and observe(modules, tree, True, cache) == record["answers"][key]["files"],
                "graded a different program",
            )
        rows[label] = {"cache": cache, "charge": spent(start)}
        print(label, len(trees), flush=True)
    write(folder / PRIVATE.name, {"seal": sha(public), "setup": setups, "rows": rows})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("search", "grade"))
    p.add_argument("folder", type=Path)
    a = p.parse_args()
    (run if a.stage == "search" else grade)(a.folder)


if __name__ == "__main__":
    main()
