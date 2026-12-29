"""Observe values on a tiny explicit product. No archive command is run."""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path


def typed(fn):
    try:
        v = fn()
        return {"type": type(v).__name__, "repr": repr(v)[:500]}
    except Exception as exc:  # noqa: BLE001 - record each failing expression
        return {"exception": type(exc).__name__}


def observations(reverse):
    from sympy import Eq, FiniteSet, Interval, ProductSet

    a, c = FiniteSet(1, 2), FiniteSet(3)
    b, line = ProductSet(a, a), ProductSet(a, c)
    pairs = FiniteSet((1, 1), (1, 2), (2, 1), (2, 2))
    larger = FiniteSet((1, 1), (1, 2), (2, 1), (2, 2), (3, 3))
    smaller = FiniteSet((1, 1), (1, 2), (2, 1))
    groups = {
        "raw": [
            lambda: b.is_subset(pairs),
            lambda: pairs.is_subset(b),
            lambda: line.is_subset(FiniteSet((1, 3), (2, 3))),
            lambda: pairs.is_superset(b),
            lambda: line.is_subset(pairs),
            lambda: Interval(1, 2).is_subset(Interval(0, 4)),
        ],
        "vary": [lambda: b.is_subset(larger), lambda: b.is_subset(smaller)],
        "printed": [lambda: type(b.rewrite(FiniteSet)), lambda: repr(b.rewrite(FiniteSet))],
        "issue": [
            lambda: b.intersection(pairs) == pairs.intersection(b),
            lambda: Eq(b, pairs).simplify(),
        ],
    }
    order = list(groups)
    if reverse:
        order.reverse()
    return {label: [typed(fn) for fn in groups[label]] for label in order}


def public():
    from expansion_checks import subsets

    bits = 0
    for i, fn in enumerate(subsets()):
        try:
            success = bool(fn())
        except Exception:  # noqa: BLE001 - match the frozen public checks
            success = False
        if success:
            bits |= 1 << i
    return bits


if __name__ == "__main__":
    deps, order = sys.argv[1:]
    sys.path[:0] = [str(Path.cwd()), deps, str(Path(__file__).resolve().parents[1])]
    reverse = order == "reverse"
    with contextlib.redirect_stdout(sys.stderr):
        import sympy  # noqa: F401 - load the package before limiting recursion

        sys.setrecursionlimit(256)
        if reverse:
            observed = observations(True)
            result = public()
        else:
            result = public()
            observed = observations(False)
    print(json.dumps({"bits": result, "values": observed}, sort_keys=True))
