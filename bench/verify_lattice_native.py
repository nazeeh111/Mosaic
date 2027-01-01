"""Verify the archived replay and integer certificates without Mosaic or the solver."""

from __future__ import annotations

import itertools

from .evidence import read, require, sha
from .verify_collective import accounting, load
from .verify_lattice import ARCHIVES, RESULTS

NATIVE = RESULTS / "lattice-native.json"
SHORT = RESULTS / "lattice-short.json"
PINS = {
    NATIVE: "ea46d7d49c401a4527811d675a207004822fedc81e5a247ae5623fc8012cda33",
    SHORT: "24fe8612780ad912dfacacf5b6b36d7ee13601a4bea2f9624ff8538752c59d0c",
}
# The emitted source is independently bound to this arithmetic and these arguments.
REDUCED = """def eat(number, need, remaining):
    from builtins import max as _mosaic_max, min as _mosaic_min
    return [_mosaic_min(number + remaining, number + need), _mosaic_max(remaining - need, 0)]
"""

# The three reviewed implementations have a total and a remainder. Each row
# denotes coefficients of (number, need, remaining, 1), in that order.
DOMAIN = ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0))
ALL = (1, 0, 1, 0)
ASKED = (1, 1, 0, 0)
NEED = (0, 1, 0, 0)
NONE = (0, 0, 0, 0)
BALANCE = (0, -1, 1, 0)
FIRST = ((-1, 1, -1, -1), (1, -1, 1, 0))
SECOND = ((1, 1, -1, -1), (-1, -1, 1, 0))
THIRD = FIRST
RETURNS = (
    ((ALL, NONE), (NEED, (1, -1, 1, 0))),
    ((ALL, NONE), (ASKED, BALANCE)),
    ((ALL, NONE), (ASKED, BALANCE)),
)


def difference(left, right, *, strict=False):
    return tuple(
        a - b - int(strict and k == 3) for k, (a, b) in enumerate(zip(left, right, strict=True))
    )


def systems(j):
    """List every way the median could differ, using just the three known branches."""
    bounds = (ALL, ASKED) if j == 0 else (BALANCE, NONE)
    pairs = ((0, 1), (0, 2), (1, 2))
    for a, b, c in itertools.product(range(2), repeat=3):
        region = (*DOMAIN, FIRST[a], SECOND[b], THIRD[c])
        values = RETURNS[0][a][j], RETURNS[1][b][j], RETURNS[2][c][j]
        for value, other in (bounds, bounds[::-1]):
            edge = difference(other, value) if j == 0 else difference(value, other)
            # The maximum of the pairwise minima can exceed the expression
            # only if both members of some pair do.
            for pair in pairs:
                yield [*region, edge, *(difference(values[k], value, strict=True) for k in pair)]
            # It can fall below it only if each pair has a smaller member.
            for xyz in itertools.product(*pairs):
                yield [*region, edge, *(difference(value, values[k], strict=True) for k in xyz)]


def check_proof(proof):
    require(proof["domain"] == "nonnegative" and len(proof["coordinates"]) == 2, "integer domain")
    count = 0
    for j, component in enumerate(proof["coordinates"]):
        expected = (ALL, ASKED) if j == 0 else (BALANCE, NONE)
        require(
            component["minimum"] is (j == 0)
            and list(map(tuple, component["leaves"])) == list(expected),
            "expression",
        )
        require(len(component["weights"]) == 176, "omitted region")
        for terms, weights in zip(systems(j), component["weights"], strict=True):
            require(
                len(terms) == len(weights) and all(type(x) is int and x >= 0 for x in weights),
                "proof multipliers",
            )
            row = [0] * 4
            for scale, form in zip(weights, terms, strict=True):
                for i, coeff in enumerate(form):
                    row[i] += scale * coeff
            require(row[:3] == [0, 0, 0] and row[-1] < 0, "unproved region")
            count += 1
    require(count == proof["systems"] == 352, "evidence count")
    return count


def verify():
    row = next(c for c in load(ARCHIVES[1])["cases"] if c["id"] == 159)
    original = load(RESULTS / "lattice-tail-search.json.gz")["rows"]["159"]["obs"]["columns"]
    require(row["pools"][69] == [386, 144], "wrong archived pair")
    participants = (386, 144, 426)
    hashes = [row["keys"][i] for i in participants]
    for path, seal in PINS.items():
        require(sha(path.read_bytes()) == seal, "published data changed")
        r = read(path)
        accounting(r["total"], r["cost"].values())
        require(
            r["status"] == "passed"
            and r["outcome"] == "exhausted"
            and r["examples"] == 18
            and r["reserved"] == 128
            and r["grid"] == 64**3
            and r["repeats"] == 2,
            "reported coverage",
        )
        require(r["audit"]["decision_replay"] and r["audit"]["consistent"], "CLI audit")
        ids = [row["base"], 386, 144, 166, 426]
        require(
            r["trace"]
            == [
                [role, row["keys"][i], row["values"][i][0]]
                for role, i in zip(["base", "input", "input", "search", "search"], ids, strict=True)
            ],
            "different source or checks",
        )
        require(r["excluded"] == [row["keys"][166]], "changed exclusion")
        require(
            [p["tree"] for p in r["programs"]] == hashes
            and [p["signs"] for p in r["programs"]] == [original[str(i)] for i in participants],
            "direction evidence",
        )
        # Exactly one of the two lattice operations would have to work
        # on a non-projective solution using two input functions.
        for first, second in itertools.combinations(participants, 2):
            a, b = original[str(first)]
            c, d = original[str(second)]
            require(
                not ((a & c) == 2**36 - 1 and not b & d)
                and not ((a | c) == 2**36 - 1 and not b | d),
                "two inputs would suffice",
            )
        (trial,) = r["trials"]
        require(
            trial["lower"]
            and trial["terms"] == list(map(list, itertools.combinations(hashes, 2)))
            and trial["examples_passed"]
            and len(trial["runs"]) == 2
            and trial["tree"] == r["solution"],
            "median",
        )
        if path == SHORT:
            require(r["solution"] == sha({"unit.py": REDUCED}), "different expression")
            count = check_proof(trial["equivalence"])
    return {
        "inputs": 2,
        "contributors": 3,
        "calls": 18,
        "additional": 128,
        "grid": 262144,
        "repeats": 2,
        "proofs": count,
    }


if __name__ == "__main__":
    print(verify())
