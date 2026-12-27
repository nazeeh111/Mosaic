"""Checks for a post hoc repair of Django's decimal formatting issue."""

from __future__ import annotations

import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

PATH = "django/utils/numberformat.py"


def load(root, name):
    spec = importlib.util.spec_from_file_location(name, root / PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.format


def outcomes(fmt):
    yield "tiny", lambda: fmt(Decimal("1e-350"), ".", 4) == "0.0000"
    yield "tiny-comma", lambda: fmt(Decimal("3e-240"), ",", 2) == "0,00"
    yield "unbounded", lambda: "e" in fmt(Decimal("1e+230"), ".", 2)
    yield "ordinary", lambda: fmt(Decimal("5.36"), ".", 1) == "5.3"
    yield "whole", lambda: fmt(Decimal("2.1e-40"), ".", 0) == "0"
    yield "negative", lambda: fmt(Decimal("-5987.62"), ".", 1) == "-5987.6"


def differential(actual, reference):
    failures = []
    n = 0
    for sign in (1, -1):
        for mantissa in (0, 1, 7, 13, 101, 7913):
            for exponent in (-451, -211, -65, -35, -11, -7, -4, -2, -1, 0, 3, 7, 219):
                number = Decimal(sign * mantissa).scaleb(exponent)
                for places in (None, 0, 1, 3, 5, 8):
                    for sep, thousand in [(".", ","), (",", ".")]:
                        for grouped in (False, True):
                            args = (number, sep, places, 3, thousand, grouped)
                            expected = reference(*args)
                            got = actual(*args)
                            n += 1
                            if expected != got:
                                failures.append(
                                    [str(number), places, sep, grouped, str(got), str(expected)]
                                )
    return {"checks": n, "divergent": len(failures), "example": failures[:2]}


def main():
    mode, src, deps, *extra = sys.argv[1:]
    sys.path[:0] = [src, deps]
    from django.conf import settings

    settings.configure(USE_TZ=False, USE_L10N=False, USE_THOUSAND_SEPARATOR=False, TIME_ZONE="UTC")
    if mode == "audit":
        print(
            json.dumps(
                differential(load(Path(extra[0]), "candidate"), load(Path(extra[1]), "positive"))
            )
        )
        return
    try:
        tests = list(outcomes(load(Path.cwd(), "candidate")))
    except SyntaxError:
        tests = list(outcomes(None))
    if mode == "signed":
        try:
            fmt = load(Path.cwd(), "signed")
        except SyntaxError:
            fmt = None
        tests.append(
            (
                "signed-zero",
                lambda: (
                    fmt(Decimal("-0.1"), ".", 0) == "-0" and fmt(Decimal("-0.04"), ".", 0) == "0"
                ),
            )
        )
    if mode == "original":
        tests = tests[:4]
    results = {}
    for name, test in tests:
        try:
            results[name] = bool(test())
        except Exception as exc:  # noqa: BLE001 - record observable failure for this input
            print(name, type(exc).__name__, file=sys.stderr)
            results[name] = False
    print(json.dumps(results))


if __name__ == "__main__":
    main()
