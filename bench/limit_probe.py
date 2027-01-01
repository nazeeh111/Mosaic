"""Post hoc extension of the precision domain to Boolean and signed integer values."""

import json
import sys
from decimal import Decimal, InvalidOperation
from itertools import product
from pathlib import Path


def exposed(fn):
    for places, expected in ((True, "0.0"), (-1, "0"), (-2, "0")):
        try:
            if fn(Decimal("-0.01"), ".", places) != expected:
                return False
        except InvalidOperation:
            return False
    return True


def calls():
    # None of these uses -0.01, the only new public decimal value.
    for sign, coeff, exp, places, sep, group in product(
        ("", "-"),
        ("0", "3", "17", "813", "9" * 37, "1" + "0" * 35 + "1"),
        (-509, -243, -61, -41, -36, -22, -15, -5, -3, -2, -1, 0, 24, 242),
        (True, False, -19, -8, -3, -2, -1, 0, 1, 3, 21, None),
        ((".", ":"), (",", "'")),
        (0, 5, (4, 2, 0)),
    ):
        yield Decimal(f"{sign}{coeff}e{exp}"), sep[0], places, group, sep[1], bool(group)


def compare(fn, reference):
    result = {"checks": 0, "divergent": 0, "example": []}
    for args in calls():
        expected = reference(*args)
        try:
            actual = fn(*args)
        except InvalidOperation:
            actual = "InvalidOperation"
        result["checks"] += 1
        if actual != expected:
            result["divergent"] += 1
            if len(result["example"]) < 2:
                result["example"].append([repr(args), str(actual), str(expected)])
    return result


if __name__ == "__main__":
    mode, src, deps, *extra = sys.argv[1:]
    sys.path[:0] = [str(Path(__file__).resolve().parent), src, deps]
    from decimal_check import load
    from django.conf import settings

    settings.configure(USE_TZ=False, USE_L10N=False, USE_THOUSAND_SEPARATOR=False, TIME_ZONE="UTC")
    candidate = load(Path.cwd(), "candidate")
    if mode == "regression":
        raise SystemExit(0 if exposed(candidate) else 1)
    row = compare(candidate, load(Path(extra[0]), "gold"))
    if mode == "certify":
        row = {"extended": row["checks"] == 12096 and row["divergent"] == 0}
    print(json.dumps(row))
