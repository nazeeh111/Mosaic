"""Compare Mosaic's scoped lower bounds to complete truth tables on small domains.

Run with python -B -m bench.verify_scope_proof. No archived programs needed.
"""

from collections import Counter, defaultdict
from itertools import combinations, product
from types import SimpleNamespace

from mosaic.diagnosis import refine
from mosaic.edits import Space
from mosaic.factors import _cover, certificate


def check_coverage():
    c = Counter()
    for n in range(1, 4):
        # Every undirected conflict graph on n bits. Compare against all assignments
        # satisfying the graph, rather than reconstructing the proof algorithm's DFS.
        allm = range(2**n)
        edges = list(combinations([2**i for i in range(n)], 2))
        for g in range(2 ** len(edges)):
            conflict = {2**i: 0 for i in range(n)}
            for i, (u, v) in enumerate(edges):
                if (g >> i) & 1:
                    conflict[u] |= v
                    conflict[v] |= u
            space = SimpleNamespace(conflicts=conflict)
            legal = [
                m
                for m in allm
                if not any(m & u and m & v for i, (u, v) in enumerate(edges) if (g >> i) & 1)
            ]
            tables = []
            for scope in allm:
                parts = sorted({m & scope for m in allm})
                for f in range(2 ** len(parts)):
                    failed = {m for i, m in enumerate(parts) if (f >> i) & 1}
                    tables.append((scope, failed))
            # Two arbitrary functions where scopes each use at most two of three bits,
            # and additional single-function cases covering all bits.
            for (left, a), (right, b) in product(tables, tables):
                if left.bit_count() == 3 and right != 0 or right.bit_count() == 3 and left != 0:
                    continue
                evidence = {}
                for scope, choices, bit in [(left, a, 1), (right, b, 2)]:
                    table = evidence.setdefault(scope, {})
                    for m in choices:
                        table[m] = table.get(m, 0) | bit
                optimum = min(int((m & left) in a) + int((m & right) in b) for m in legal)
                for k in (1, 2):
                    proof = _cover(space, evidence, k, 32)
                    assert bool(proof) == (optimum >= k), (
                        n,
                        g,
                        left,
                        a,
                        right,
                        b,
                        optimum,
                        k,
                        proof,
                    )
                    c["cover_calls"] += 1
                    if proof:
                        assert _cover(space, evidence, k, proof["nodes"] - 1) is None
                        c["coverage_confirmed"] += 1
                    c["assignments_compared"] += len(legal)
    return c


def check_trace():
    names = ["a", "b", "joint"]
    scopes = {"a": ["x", "y"], "b": ["y", "z"]}
    counts = Counter()
    for req in ({}, {"x": ["y"]}, {"y": ["x", "z"]}, {"x": ["z"], "z": ["x"]}):
        original = {"x": None, "y": None, "z": None}
        sp = Space(original, [{**original, k: "on"} for k in original], requires=req)
        roots = range(8)
        legal = [
            m
            for m in roots
            if all(
                not (m & (1 << "xyz".index(p))) or all(m & (1 << "xyz".index(q)) for q in deps)
                for p, deps in req.items()
            )
        ]
        assert legal == [m for m in roots if sp.valid(m)]
        for f, g in product(range(16), repeat=2):
            for h in (0, 255, 85):
                # Full deterministic answer for every actual program, isolated
                # or multi-path.
                values = {
                    m: ((f >> (m & 3)) & 1) | (((g >> (m >> 1)) & 1) << 1) | (((h >> m) & 1) << 2)
                    for m in roots
                }
                best = min(3 - values[m].bit_count() for m in legal)
                indiv = [
                    core for core in range(1, 8) if all(values[m] & core != core for m in legal)
                ]
                for roster in ((0, 1, 2, 3, 4), (0, 2, 5, 7), (0, 1, 6, 7), (0, 1, 2, 4, 7)):
                    if any(values[m] == 7 for m in roster if m in legal):
                        continue
                    for hide in (0, 1, 2, 4, 3, 5, 6):
                        optimistic = {}
                        partial = {}
                        trace = []
                        for m in roster:
                            u = hide if m and (values[m] | hide) != 7 else 0
                            raw = values[m] & ~u
                            trace.append({"mask": m, "passed": raw, "unknown": u})
                            if m in legal:
                                optimistic[m] = raw | u
                                if u:
                                    partial[m] = u
                        while True:
                            residual, query = refine(optimistic, partial, names, False)
                            if not query:
                                break
                            m, _ = query
                            partial.pop(m)
                            trace.append({"mask": m, "passed": values[m], "unknown": 0})
                            optimistic[m] = values[m]
                        proof = certificate(sp, names, scopes, trace, residual) or {}
                        counts["full_trace_trials"] += 1
                        counts["partial_trials"] += bool(hide)
                        counts["any_certificate"] += bool(proof)
                        counts["globally_achievable"] += best == 0
                        if proof:
                            assert best > 0
                        if "minimum_missing" in proof:
                            counts["minimum_missing"] += 1
                            assert proof["minimum_missing"]["count"] == best
                            assert 3 - values[residual["witness"]].bit_count() == best
                        if "conflict" in proof:
                            counts["conflict"] += 1
                            core = proof["conflict"]
                            bitmask = sum(1 << names.index(name) for name in core["checks"])
                            assert bitmask in indiv
                            if core["minimum_cardinality"]:
                                counts["least_conflict"] += 1
                                assert bitmask.bit_count() == min(c.bit_count() for c in indiv)
    return counts


def aliases():
    words = ["a", "b", "a b", "a a", "b a", "a a b", "a b a", "z", "a b b", "b b"]
    for base in words:
        for a, b in combinations(words, 2):
            sp = Space(
                {"x": base, "y": None},
                [{"x": a, "y": None}, {"x": b, "y": None}, {"x": base, "y": "diff"}],
            )
            candidates = defaultdict(list)
            allowed = [m for m in range(sp.full + 1) if sp.valid(m)]
            for m in allowed:
                candidates[tuple(sp.render(m).items())].append(m)
            if len(candidates) < len(allowed):
                return sp


def synthetic():
    v = [
        "def f(x, y, limit):\n    return " + expr + "\n"
        for expr in ("x > limit", "x <= limit", "y < limit")
    ]
    base = {"x.py": v[0], "y.py": None, "z.py": None}
    sp = Space(
        base,
        [{**base, "x.py": t} for t in v[1:]]
        + [dict(base, **{"y.py": "p"}), dict(base, **{"z.py": "q"})],
        compose=True,
    )
    assert sp.compositions
    return sp


def check_contents(space):
    paths = tuple(space.base)
    groups = {"a": [paths[0]], "b": [paths[1]]}
    names = ["a", "b", "joint"]
    masks = range(space.full + 1)
    legal = {m: space.render(m) for m in masks if space.valid(m)}
    coords = {p: list(dict.fromkeys(t[p] for t in legal.values())) for p in paths}
    # For each distinct tuple of per-file values, check that equal bit
    # selections at a path cannot yield different bytes there.
    classes = {}
    for m, tree in legal.items():
        for p in paths:
            assert classes.setdefault((p, m & space.paths[p]), tree[p]) == tree[p]

    def by_file(m, i):
        return coords[paths[i]].index(legal[m][paths[i]])

    # Keep only one full mask per file version on each axis. Test every
    # possible single-check answer table on both files.
    chosen = {}
    for m, tree in legal.items():
        for i in range(2):
            chosen.setdefault((i, by_file(m, i)), m)
    totals = Counter()
    for f, g in product(*[range(1 << len(coords[p])) for p in paths[:2]]):
        for h in (lambda m: True, lambda m: not legal[m][paths[-1]]):
            allrows = {
                m: ((f >> by_file(m, 0)) & 1) | ((g >> by_file(m, 1)) & 1) << 1 | int(h(m)) << 2
                for m in legal
            }
            sample = {m: allrows[m] for m in chosen.values()}
            if 7 in sample.values():
                continue
            task, query = refine(sample, {}, names, False)
            assert query is None
            trace = [{"mask": m, "passed": v} for m, v in sample.items()]
            proof = certificate(space, names, groups, trace, task) or {}
            totals["cases"] += 1
            if proof:
                assert 7 not in allrows.values()
            if "minimum_missing" in proof:
                totals["min_missing"] += 1
                assert proof["minimum_missing"]["count"] == 3 - max(
                    v.bit_count() for v in allrows.values()
                )
            if "conflict" in proof:
                totals["conflicts"] += 1
                core = sum(1 << names.index(q) for q in proof["conflict"]["checks"])
                impossible = [c for c in range(1, 8) if all(m & c != c for m in allrows.values())]
                assert core in impossible and core.bit_count() == min(
                    c.bit_count() for c in impossible
                )
    return totals


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    for name, check in [
        ("Conflict graphs", check_coverage),
        ("Partial evidence", check_trace),
        ("Multiple recipes for identical bytes", lambda: check_contents(aliases())),
        ("Synthetic edits", lambda: check_contents(synthetic())),
    ]:
        print(name, dict(check()), flush=True)


if __name__ == "__main__":
    main()
