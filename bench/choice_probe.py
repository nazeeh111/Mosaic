"""The promoted regression and a separate, seeded grade for two rejected repairs."""

import json
import random
import sys
from decimal import Decimal
from pathlib import Path


def fresh():
    rng = random.Random(20270101)
    seen = set()
    while len(seen) < 8192:
        places = rng.choice([None, 0, 1, 2, 4, 6, 9, 17, 29, 31])
        width = rng.randrange(2, 46)
        coefficient = rng.choice(
            [10**width - 1, 10 ** (width - 1) + 1, rng.randrange(10 ** (width - 1), 10**width)]
        )
        e = rng.choice([rng.randint(-450, 240), rng.randint(-3, 3) - width - (places or 0)])
        value = Decimal(f"{rng.choice([-1, 1]) * coefficient}e{e}")
        sep, thousands = rng.choice([(".", ","), (",", " "), ("·", "_")])
        args = (
            value,
            sep,
            places,
            rng.choice([2, 4, (3, 2, 0)]),
            thousands,
            rng.choice([False, True]),
        )
        if args not in seen:
            seen.add(args)
            yield args


def compare(actual, reference):
    result = {"checks": 0, "divergent": 0, "example": []}
    for args in fresh():
        expected = reference(*args)
        got = actual(*args)
        result["checks"] += 1
        if got != expected:
            result["divergent"] += 1
            if len(result["example"]) < 2:
                result["example"].append([str(args), str(got), str(expected)])
    return result


def main():
    mode, src, deps, *args = sys.argv[1:]
    sys.path[:0] = [str(Path(__file__).resolve().parent), src, deps]
    from decimal_check import load
    from django.conf import settings

    settings.configure(USE_TZ=False, USE_L10N=False, USE_THOUSAND_SEPARATOR=False, TIME_ZONE="UTC")
    if mode == "regression":
        fmt = load(Path.cwd(), "candidate")
        return int(fmt(Decimal("-0.0001"), ".", 3) != "0.000")
    if mode in ("gate", "certify"):
        report = compare(load(Path.cwd(), "candidate"), load(Path(args[0]), "reference"))
        if mode == "certify":
            report = {"fresh": report["checks"] == 8192 and report["divergent"] == 0}
        print(json.dumps(report))
        return 0
    raise ValueError(mode)


if __name__ == "__main__":
    raise SystemExit(main())
