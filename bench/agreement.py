"""Does an edit recur among programs with complementary failures? See AGREEMENT.md."""

from __future__ import annotations

import argparse
import operator
from collections import defaultdict
from functools import reduce
from pathlib import Path

from mosaic.edits import Space, bits
from mosaic.engine import solve
from mosaic.workspace import digest

from .controlled import elapsed, timer
from .evidence import save
from .kernels import FRESH, Kernel, walk
from .sources import DATA

METHODS = ("adaptive", "agreement", "paired", "additive", "consensus")


def propose(space, rows, target):
    """Close single edit sets under occurrence in completely measured inputs."""
    if target in rows.values():
        return None
    carriers = defaultdict(list)
    for mask in set(space.originals).intersection(rows):
        if rows[mask] is not None:
            for b in bits(mask):
                carriers[b].append(mask)
    scores = {}
    for group in carriers.values():
        profiles = {rows[m] for m in group}
        if len(profiles) < 2 or reduce(operator.or_, profiles) != target:
            continue
        common = reduce(operator.and_, group)
        if common not in rows and space.valid(common):
            scores[common] = (-len(profiles), -len(group), common.bit_count(), common)
    for mask in sorted(scores, key=scores.get):
        if space.parses(mask):
            return mask
    return None


def run(kernel, base, texts, seed, method, budget):
    start = timer()
    dataset = [{"unit.py": t} for t in texts]
    space = Space({"unit.py": base}, dataset)
    labels = [str(i) for i in range(len(kernel.public))]
    memo = {}

    def observe(tree, role):
        text = tree["unit.py"]
        if text in memo:
            return {"passed": memo[text], "cached": True}
        memo[text] = kernel.measure(text)
        return {"passed": memo[text]}

    issued = None
    if method == "agreement":
        initial = solve(space, labels, observe, budget=0, seed=seed)
        rows = {r["mask"]: r["passed"] for r in initial["trace"]}
        issued = propose(space, rows, (1 << len(labels)) - 1)
        if issued is not None:
            tree = space.render(issued)
            if tree["unit.py"] in memo:
                issued = None
            else:
                observe(tree, "initial")
    result = solve(
        space,
        labels,
        observe,
        budget=budget - int(issued is not None),
        method="adaptive" if method == "agreement" else method,
        seed=seed,
        memory=[issued] if issued is not None else [],
    )
    candidate = space.render(result["winner"])["unit.py"] if result["winner"] is not None else None
    if len(memo) != len(result["trace"]):
        raise ValueError("a measured tree is missing")
    return candidate, {
        "status": result["status"],
        "queries": len(memo),
        "extra": result["attempts"] + int(issued is not None),
        "issued": issued,
        "search": elapsed(start),
    }


def trial(kernel, seed):
    started = timer()
    base = kernel.broken(seed)
    runs = [walk(base, kernel.sites, i, seed, kernel.measure) for i in range(4)]
    texts = list(dict.fromkeys(t for r in runs for t in r))
    key = digest([kernel.name, base])
    gen = elapsed(started)
    decisions = {
        f"{arm}/{cap}": run(kernel, base, texts, seed, arm, cap)
        for arm in METHODS
        for cap in (1, 8)
    }

    # All choices precede any use of the 64 held-out examples.
    def accepts(text):
        return (
            text is not None
            and kernel.measure(text) == (1 << len(kernel.public)) - 1
            and kernel.measure(text, True) == (1 << len(kernel.private)) - 1
        )

    began = timer()
    failed = not accepts(base) and not any(accepts(t) for t in texts)
    control = elapsed(began)
    results = {}
    for name, (choice, row) in decisions.items():
        start = timer()
        ok = accepts(choice)
        check = elapsed(start)
        row.update(
            accepted=ok,
            novel=bool(failed and ok and choice not in texts),
            exact=choice == kernel.text,
            answer=digest(choice) if choice else None,
        )
        row["total"] = {
            k: gen[k] + row["search"][k] + control[k] + check[k] for k in ("cpu", "wall")
        }
        results[name] = row
    return {
        "task": key,
        "kernel": kernel.name,
        "seed": seed,
        "agents": 4,
        "agent_evaluations": sum(map(len, runs)),
        "generation": gen,
        "snapshots": len(texts),
        "failed": failed,
        "methods": results,
        "inference_usd": 0,
        "recovery_model_calls": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DATA / "agreement.jsonl")
    args = parser.parse_args()
    rows = []
    for k in FRESH:
        kernel = Kernel(k)
        part = [trial(kernel, s) for s in range(44800, 44836)]
        rows.extend(part)
        print(
            k,
            sum(r["failed"] for r in part),
            sum(r["methods"]["agreement/8"]["issued"] is not None for r in part),
            {m: sum(r["methods"][m]["novel"] for r in part) for m in part[0]["methods"]},
            flush=True,
        )
    save(args.out, rows, lines=True)


if __name__ == "__main__":
    main()
