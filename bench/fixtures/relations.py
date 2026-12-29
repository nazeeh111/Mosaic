"""Thirteen known examples for the second, exposed SymPy development experiment."""

import contextlib
import json
import sys
from pathlib import Path

sys.path[:0] = [
    str(Path.cwd()),
    sys.argv[1],
    str(Path(__file__).resolve().parent),
    str(Path(__file__).resolve().parents[1]),
]


def checks():
    from promotion import cases
    from sympy import Eq, FiniteSet, Interval, ProductSet, S, Symbol

    target = cases()
    a = FiniteSet(1, 2)
    product = ProductSet(a, a)
    pairs = FiniteSet((1, 1), (1, 2), (2, 1), (2, 2))
    y = Symbol("y")
    unknown = Eq(FiniteSet(1), FiniteSet(y))
    target.update(
        strict=lambda: all(
            v.is_proper_subset(w) is False and v.is_proper_superset(w) is False
            for v, w in ((product, pairs), (pairs, product))
        ),
        interval_equality=lambda: (
            Eq(ProductSet(FiniteSet(1), FiniteSet(2)), Interval(1, 2)) is S.false
        ),
        empty_equality=lambda: (
            Eq(product, S.EmptySet) is S.false and Eq(S.EmptySet, product) is S.false
        ),
        symbolic=lambda: isinstance(unknown, Eq) and unknown.simplify() == unknown,
    )
    return target


def measure():
    results = {}
    errors = {}
    tasks = checks()
    sys.setrecursionlimit(256)
    for k, fn in tasks.items():
        try:
            results[k] = bool(fn())
        except Exception as exc:  # noqa: BLE001 - expose the named check that raised
            results[k] = False
            errors[k] = type(exc).__name__
    return {"checks": results, "errors": errors}


if __name__ == "__main__":
    with contextlib.redirect_stdout(sys.stderr):
        observed = measure()
    print(json.dumps(observed, sort_keys=True))
