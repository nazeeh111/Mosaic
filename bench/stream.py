"""Controlled streaming test. No hosted models or replayed success labels."""

from __future__ import annotations

import json
from collections import Counter

from mosaic.edits import Space
from mosaic.engine import remap, solve
from mosaic.workspace import digest

from .controlled import elapsed, timer
from .kernels import FRESH, TRANSFER, Kernel, walk
from .sources import DATA

ARMS = ("cache", "carry", "greedy", "paired", "batch")


def search(kernel, base, seed, source, mode):
    started = timer()
    cache = {}
    prior = []
    items = {}
    calls = extra = retained = 0
    candidate = None
    rounds = []
    names = [str(i) for i in range(len(kernel.public))]
    steps = [4] if mode == "batch" else range(1, 5)

    def observe(tree, role):
        nonlocal calls
        text = tree["kernel.py"]
        used = role != "base" and text in cache
        if not used:
            calls += 1
            cache[text] = kernel.measure(text)
        return {"passed": cache[text], "cached": used}

    for workers in steps:
        texts = list(dict.fromkeys(t for r in source[:workers] for t in r))
        space = Space({"kernel.py": base}, [{"kernel.py": t} for t in texts])
        memory = remap(space, items, prior) if mode == "carry" else ()
        method = mode if mode in ("greedy", "paired") else "adaptive"
        result = solve(
            space,
            names,
            observe,
            method=method,
            seed=seed,
            budget=12 if mode == "batch" else 3,
            memory=memory,
        )
        items = space.items
        prior = result["trace"]
        extra += result["attempts"]
        retained += sum(o["role"] == "retained" for o in prior)
        rounds.append({"workers": workers, "trace": digest(prior), "status": result["status"]})
        if result["winner"] is not None:
            candidate = space.render(result["winner"])["kernel.py"]
            break
    return candidate, {
        "workers": workers,
        "calls": calls,
        "extra": extra,
        "retained": retained,
        "rounds": rounds,
        "search": elapsed(started),
    }


def trial(kernel, seed):
    base = kernel.broken(seed)
    runs = []
    fees = []
    for i in range(4):
        start = timer()
        runs.append(walk(base, kernel.sites, i, seed, kernel.measure))
        fees.append(elapsed(start))
    plans = {name: search(kernel, base, seed, runs, name) for name in ARMS}

    def accepts(text):
        return (
            text is not None
            and kernel.measure(text) == (1 << len(kernel.public)) - 1
            and kernel.measure(text, True) == (1 << len(kernel.private)) - 1
        )

    if accepts(base):
        raise ValueError("passing base")
    outcomes = {}
    for name, (text, row) in plans.items():
        start = timer()
        passed = accepts(text)
        check = elapsed(start)
        charge = {
            kind: sum(f[kind] for f in fees[: row["workers"]]) + row["search"][kind] + check[kind]
            for kind in ("wall", "cpu")
        }
        outcomes[name] = {
            **row,
            "passed": passed,
            "exact": text == kernel.text,
            "cost": charge,
            "decision": digest(text) if text else None,
        }
    return {
        "kernel": kernel.name,
        "task": digest([kernel.name, base]),
        "seed": seed,
        "methods": outcomes,
    }


def main():
    path = DATA / "stream.jsonl"
    rows = []
    with path.open("x") as out:
        for name in (*TRANSFER, *FRESH):
            kernel = Kernel(name)
            for seed in range(12400, 12424):
                row = trial(kernel, seed)
                rows.append(row)
                out.write(json.dumps(row, sort_keys=True) + "\n")
                out.flush()
            print(
                name,
                {arm: sum(r["methods"][arm]["passed"] for r in rows[-24:]) for arm in ARMS},
                flush=True,
            )
    for arm in ARMS:
        stats = Counter()
        for row in rows:
            result = row["methods"][arm]
            stats.update(
                {k: result[k] for k in ("workers", "calls", "extra", "retained", "passed", "exact")}
            )
            stats.update(result["cost"])
        print(arm, dict(stats))
    print(
        "cache/carry",
        Counter((r["methods"]["cache"]["passed"], r["methods"]["carry"]["passed"]) for r in rows),
    )


if __name__ == "__main__":
    main()
