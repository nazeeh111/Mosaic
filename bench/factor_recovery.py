"""Run the actual planner on indivisible file choices and check its claims against all programs."""

from __future__ import annotations

import json
from time import perf_counter, process_time

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.factors import certificate

from .evidence import require
from .verify_factors import PUBLIC, project, unpack
from .verify_fresh import read_gz


def replay(case, record, *, method="adaptive"):
    pin, table, points = unpack(case, record)
    paths, columns = pin["paths"], pin["columns"]

    # A missing override denotes the original file. Distinct additions to
    # the same path conflict. No patch is synthesized from a digest.
    def encode(point):
        return {p: c[x] if x else None for p, c, x in zip(paths, columns, point, strict=True)}

    def decode(tree):
        return tuple(
            c.index(tree[p]) if tree[p] is not None else 0
            for p, c in zip(paths, columns, strict=True)
        )

    start, cpu = perf_counter(), process_time()
    space = Space(encode(points[0]), [encode(x) for x in pin["inputs"].values()])
    names = pin["names"] + ["preserve-local-passes"]
    isolated = {n: [paths[j]] for n, j in zip(pin["names"], pin["groups"], strict=True)}
    target = (1 << len(names)) - 1
    requested = set()

    def query(point):
        requested.add(point)
        return table[point]["bits"]

    def measure(tree, role):
        p = decode(tree)
        local = sum(query(project(p, j)) & (1 << i) for i, j in enumerate(pin["groups"]))
        # The integrated check runs on the full program. It loses when
        # any passing local answer changes to failure after integration.
        compatible = not (local & ~query(p))
        return {"passed": local | (int(compatible) << len(pin["names"]))}

    result = solve(space, names, measure, budget=1, method=method, isolate=isolated)
    proof = certificate(space, names, isolated, result["trace"], result["residual"])
    timing = {"seconds": perf_counter() - start, "cpu": process_time() - cpu}
    rows = [decode(space.render(r["mask"])) for r in result["trace"]]
    charged = {k: sum(table[p]["charge"][k] for p in requested) for k in ("seconds", "cpu")}

    # Below this line the oracle reads the entire table independently.
    # No complete-table label is available to the planner.
    evidence = set(requested)
    masks, complete = space.universe(4096)
    require(
        complete
        and len(masks) == len(points)
        and {decode(space.render(m)) for m in masks} == set(points),
        "wrong finite domain",
    )
    truth = {}
    for p in points:
        passed = {
            n
            for i, (n, j) in enumerate(zip(pin["names"], pin["groups"], strict=True))
            if table[project(p, j)]["checks"][n]
        }
        if all(table[p]["checks"][n] for n in passed):
            passed.add(names[-1])
        truth[p] = set(names) - passed
    require(
        all(
            result["trace"][i]["passed"] == target - sum(1 << names.index(n) for n in truth[p])
            for i, p in enumerate(rows)
        ),
        "inconsistent measurement",
    )
    optimum = min(map(len, truth.values()))
    if result["winner"] is not None:
        point = decode(space.render(result["winner"]))
        require(
            not truth[point]
            and point in evidence
            and table[point]["bits"] == target >> 1
            and not proof,
            "invalid success",
        )
    else:
        point = decode(space.render(result["residual"]["witness"]))
        require(truth[point] == set(result["residual"]["missing"]), "invalid witness")
        if proof and "minimum_missing" in proof:
            require(
                len(truth[point]) == proof["minimum_missing"]["count"] == optimum,
                "invalid lower bound",
            )
        if proof and "conflict" in proof:
            conflict = set(proof["conflict"]["checks"])
            require(all(conflict & miss for miss in truth.values()), "false conflict")
    return {
        "status": result["status"],
        "point": point,
        "tree": table[point]["tree"],
        "programs": len(rows),
        "probes": len(evidence),
        "charge": charged,
        "planning": timing,
        "missing": sorted(truth[point]),
        "optimal_missing": optimum,
        "scope_certificate": proof,
    }


if __name__ == "__main__":
    print(json.dumps({c: replay(c, r) for c, r in read_gz(PUBLIC).items()}, indent=2))
