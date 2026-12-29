"""Observe SymPy 20438. Pass the checkout and dependencies as arguments.

P denotes a product and F an explicit set. Every decided comparison is
checked against Python tuples and sets. The output has no score or verdict.
"""

# Retain the independent observer’s function bodies.
# Each lambda is invoked within its iteration.
# ruff: noqa: C408, BLE001, B023
import json
import sys
from collections import Counter, defaultdict
from itertools import combinations, product
from pathlib import Path

source = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(source), str(Path(sys.argv[2]).resolve())]
import sympy

if Path(sympy.__file__).resolve() != source / "sympy/__init__.py":
    raise ImportError("Expected SymPy from the requested checkout")
from sympy import Eq, FiniteSet, ProductSet, S


def subsets(items):
    for size in range(len(items) + 1):
        yield from combinations(items, size)


def targets(points):
    yield from (("grid", subset) for subset in subsets(tuple(product((1, 2), repeat=2))))
    for shape, extra in (("scalar", 1), ("unary", (1,)), ("triple", (1, 1, 1))):
        yield shape, (extra,)
        yield shape, points + (extra,)


def observe(call, expected):
    try:
        value = call()
    except Exception as exc:
        return "error:" + type(exc).__name__
    if value is None:
        return "unknown"
    if value is True or value is S.true:
        actual = True
    elif value is False or value is S.false:
        actual = False
    else:
        return "undecided:" + type(value).__name__
    return ("agree_" if actual == expected else "disagree_") + str(actual).lower()


def rewrite(p, points):
    try:
        out = p.rewrite(FiniteSet)
        if out == p:
            return "unchanged"
        if isinstance(out, FiniteSet) or out is S.EmptySet:
            return "match" if out == FiniteSet(*points) else "different"
        return "other:" + type(out).__name__
    except Exception as exc:
        return "error:" + type(exc).__name__


def main():
    counts = defaultdict(Counter)
    cases, rewrites = [], []
    factors = list(subsets((1, 2)))[1:]
    for a, b in product(factors, repeat=2):
        points = tuple(product(a, b))
        p = ProductSet(FiniteSet(*a), FiniteSet(*b))
        for shape, explicit in targets(points):
            f = FiniteSet(*explicit)
            x, y = set(points), set(explicit)
            relation = (
                "equal"
                if x == y
                else "proper_subset"
                if x < y
                else "proper_superset"
                if x > y
                else "incomparable"
            )
            counts["relation"][relation] += 1
            observed = {}
            for label, left, right, u, v in (("PF", p, f, x, y), ("FP", f, p, y, x)):
                for name, call, expected in (
                    ("subset", lambda: left.is_subset(right), u <= v),
                    ("superset", lambda: left.is_superset(right), u >= v),
                    ("proper_subset", lambda: left.is_proper_subset(right), u < v),
                    ("proper_superset", lambda: left.is_proper_superset(right), u > v),
                    ("Eq", lambda: Eq(left, right), u == v),
                    ("Eq.simplify", lambda: Eq(left, right).simplify(), u == v),
                ):
                    key = label + "." + name
                    status = observe(call, expected)
                    counts[key][status] += 1
                    observed[key] = status
            cases.append(
                dict(
                    factors=(a, b),
                    explicit=explicit,
                    shape=shape,
                    expected=relation,
                    observed=observed,
                )
            )
        status = rewrite(p, points)
        counts["rewrite"][status] += 1
        rewrites.append(dict(factors=(a, b), observed=status))
    print(
        json.dumps(
            dict(counts=counts, cases=cases, rewrites=rewrites),
            sort_keys=True,
            separators=(",", ":"),
        )
    )


if __name__ == "__main__":
    main()
