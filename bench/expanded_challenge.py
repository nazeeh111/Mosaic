"""Reconstruct, intervene and run the two accepted expansion answers on larger grids."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from mosaic.edits import Space, bits
from mosaic.workspace import digest

from .challenge import execute
from .evidence import gate, read, save
from .native import apply_bytes, checkout, run, upstream_diff
from .native import read as read_tree
from .sources import DATA, build_pool, candidates, manifest, prepare
from .study import atomic, patch

SCRIPT = Path(__file__).resolve().with_name("expanded_edges.py")


def variants(space, case):
    # Coordinates from the public result files. Check them against
    # Git-applied tree hashes and both claims about source membership.
    if case == "12262":
        return {"base": 0, "recovered": 8192, "rejected": 2048}
    swap = 1 << 37
    if space.swaps[swap] != (16, 32):
        raise ValueError("changed exchange")
    docs = 4194304 | 16777216
    return {
        "base": 0,
        "recovered": docs | swap,
        "documentation": docs,
        "exchange_only": swap,
        "restore_host": 16,
        "restore_donor": 32,
    }


def measure(case, experiment):
    out = DATA / "expanded-check" / case
    out.mkdir(parents=True, exist_ok=True)
    config = manifest(expanded=True)
    prepare(config, case)
    pool = candidates(config, [case])[case]
    prior = experiment["expanded"]
    with checkout(case, tests=False) as root:
        base, trees = build_pool(case, root, pool)
        if pool != experiment["pool"] or digest(base) != prior["base"]:
            raise ValueError("input drift")
        space = Space(base, list(trees.values()))
        masks = variants(space, case)
        ids = {label: digest(space.render(mask)) for label, mask in masks.items()}
        if not prior["gates"][ids["recovered"]]["repeat"]["passed"]:
            raise ValueError("different solution")
        if case == "12262" and prior["gates"][ids["rejected"]]["passed"]:
            raise ValueError("different rejection")
        for m in masks.values():
            if not space.valid(m):
                raise ValueError("invalid intervention")
        apply_bytes(root, upstream_diff(case, False))
        reference, timing = execute(case, root, SCRIPT)
        repeat, other = execute(case, root, SCRIPT)
        if not reference or reference != repeat:
            raise ValueError("unstable reference")
        groups = Counter(row[0] for row in reference)
        print(case, "reference", dict(groups), flush=True)
    pin = {
        "reference": digest(reference),
        "task": digest(experiment),
        "fixture": digest(SCRIPT.read_bytes()),
        "ids": ids,
    }
    path = out / "pin.json"
    if path.exists() and read(path) != pin:
        raise ValueError("changed experiment")
    atomic(path, pin)
    rows = {}
    with checkout(case, tests=True) as root:
        for label, mask in masks.items():
            file = out / f"{label}.json"
            tree = space.render(mask)
            payload = patch(base, tree)
            if label == "recovered" and digest(payload) != prior["gates"][ids[label]]["patch"]:
                raise ValueError("wrong bytes")
            if file.exists():
                rows[label] = read(file)
                continue
            if read_tree(root, case) != base:
                raise ValueError("not at base")
            if payload:
                apply_bytes(root, payload)
            if tree != read_tree(root, case):
                raise ValueError("Git mismatch")
            responses, cost = execute(case, root, SCRIPT)
            misses = Counter(a[0] for a, b in zip(reference, responses, strict=True) if a != b)
            evidence = run(case, root, "oracle")
            if "error" in evidence:
                raise ValueError("unknown upstream result")
            if read_tree(root, case) != tree:
                raise ValueError("checker changed bytes")
            rows[label] = {
                **cost,
                "mismatches": dict(misses),
                "upstream": gate(evidence),
                "patch": digest(payload),
                "observations": digest(responses),
                "edits": list(bits(mask)),
            }
            print(case, label, dict(misses), evidence["passed"], flush=True)
            atomic(file, rows[label])
            for f, text in base.items():
                (root / f).write_bytes(text.encode())
    return {**pin, "groups": dict(groups), "reference_costs": [timing, other], "cases": rows}


def main():
    data = SCRIPT.with_name("results") / "expansion.jsonl"
    study = {r["case"]: r for r in map(json.loads, data.read_bytes().splitlines())}
    result = {c: measure(c, study[c]) for c in ("12262", "15809")}
    save(DATA / "expanded-check" / "summary.json", result)


if __name__ == "__main__":
    main()
