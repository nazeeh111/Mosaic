"""Extra comparisons on a fixed neighborhood of the signed decimal boundary."""

import json
import sys
from decimal import Decimal
from itertools import product
from pathlib import Path


def cases():
    for p, sign, off in product(range(17), ("", "-"), range(-4, 2)):
        for k in (0, 1, 2, 5, 9, 10, 11, 49, 50, 51, 90, 99, 100, 101, 999, 1001, 9999):
            yield "ordinary", Decimal(f"{sign}{k}e{off - p}"), p
        # Adjacent values in a base-10 system with 36 significant digits.
        e = off - p
        for k, exp in ((10**36 - 1, e - 36), (10**35, e - 35), (10**35 + 1, e - 35)):
            yield "precise", Decimal(f"{sign}{k}e{exp}"), p


def compare(actual, reference):
    stats = {k: {"checks": 0, "divergent": 0, "example": []} for k in ("ordinary", "precise")}
    for kind, number, p in cases():
        row = stats[kind]
        for sep, grouped in product((".,", ",."), (False, True)):
            args = (number, sep[0], p, 3, sep[1], grouped)
            expected, found = reference(*args), actual(*args)
            row["checks"] += 1
            if expected != found:
                row["divergent"] += 1
                if len(row["example"]) < 2:
                    row["example"].append([str(number), p, sep, grouped, str(found), str(expected)])
    return stats


if __name__ == "__main__":
    _, src, deps, candidate, gold = sys.argv[1:]
    sys.path[:0] = [str(Path(__file__).resolve().parent), src, deps]
    from decimal_check import load
    from django.conf import settings

    settings.configure(USE_TZ=False, USE_L10N=False, USE_THOUSAND_SEPARATOR=False, TIME_ZONE="UTC")
    print(json.dumps(compare(load(Path(candidate), "candidate"), load(Path(gold), "reference"))))
