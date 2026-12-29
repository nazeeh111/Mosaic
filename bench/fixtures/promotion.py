"""Nine disclosed obligations for the finite-product development case."""

from __future__ import annotations

import contextlib
import json
import sys
from itertools import product
from pathlib import Path


def cases():
    from expansion_checks import NAMES, subsets
    from sympy import Eq, FiniteSet, ProductSet, S

    args = (1, 2)
    a = FiniteSet(*args)
    x = ProductSet(a, a)
    y = FiniteSet(*product(args, repeat=2))
    return {
        **dict(zip(NAMES["20438"], subsets(), strict=True)),
        "symmetry": lambda: x.intersection(y) == y.intersection(x),
        "equal": lambda: Eq(x, y).simplify() is S.true,
        "explicit": lambda: x.rewrite(FiniteSet) == y,
    }


def measure():
    checks, errors = {}, {}
    tests = cases()
    sys.setrecursionlimit(256)
    for key, fn in tests.items():
        try:
            checks[key] = bool(fn())
        except Exception as exc:  # noqa: BLE001 - preserve failures including recursion
            checks[key] = False
            errors[key] = type(exc).__name__
    return {"checks": checks, "exceptions": errors}


if __name__ == "__main__":
    sys.path[:0] = [str(Path.cwd()), sys.argv[1], str(Path(__file__).resolve().parents[1])]
    with contextlib.redirect_stdout(sys.stderr):
        result = measure()
    print(json.dumps(result, sort_keys=True))
