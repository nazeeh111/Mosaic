"""After grading, enumerate every recorded edit combination on the aggregate-test misses."""

from __future__ import annotations

import argparse
from collections import Counter
from functools import reduce
from operator import or_
from pathlib import Path

from .controlled import elapsed, timer
from .evidence import require, sha
from .verify_experience import regenerate, score
from .verify_fresh import RESULTS, read_gz, write
from .verify_records import ALL, FROZEN, GRADE, PUBLIC, VERIFIED, charge, recount

OUT = RESULTS / "records-misses.json.gz"
SEAL = "301b05038a66315753e17eb77392de4d5c06216ea14a78fe28ff6337848cdfce"


def missing(public):
    return {
        key: row
        for key, row in public["rows"].items()
        if row["arms"]["record"]["status"] == "budget"
    }


def enumerate_cases(public):
    from .record_inputs import Library

    start = timer()
    rows = {}
    for key, row in sorted(missing(public).items()):
        name, seed = key.split("-")
        k = Library(name, grade=True)
        base, originals, render, _ = regenerate(k, int(seed))
        require(sha(base) == row["source"] and reduce(or_, originals) <= 1023, "reconstruction")
        answers = []
        exact = None
        for mask in range(reduce(or_, originals) + 1):
            text = render(mask)
            if text == k.text:
                exact = mask
            answers.append(list(score(text, k)))
        rows[key] = {"answers": answers, "exact": exact}
        print(key, len(answers), exact, len([x for x, v in answers if x == ALL]), flush=True)
    return {"public": sha(public), "rows": rows, "cost": elapsed(start)}


def review(public, data):
    require(
        sha(public) == data["public"] and data["rows"].keys() == missing(public).keys(),
        "population",
    )
    summary = Counter()
    for key, trial in sorted(missing(public).items()):
        row = data["rows"][key]
        listing = row["answers"]
        width = reduce(or_, (m for run in trial["runs"] for m in run))
        require(len(listing) == width + 1 <= 1024, "incomplete table")
        for bits, ok in listing:
            require(
                type(bits) is int
                and 0 <= bits <= ALL
                and type(ok) is bool
                and (bits == ALL or not ok),
                "invalid answer",
            )
        for method, arm in trial["arms"].items():
            if method == "tips":
                coords = reduce(or_, (r[-1] for r in trial["runs"]))
                tips = [1 << i for i in range(width.bit_length()) if 1 << i & coords]
            for m, k, _ in arm["chain"]:
                if method == "tips":
                    m = sum(b for i, b in enumerate(tips) if m & (1 << i))
                require(listing[m][0] == trial["programs"][k], "inconsistent table")
        exact = row["exact"]
        require(
            exact is None
            or (type(exact) is int and 0 <= exact <= width and listing[exact] == [ALL, True]),
            "original failed",
        )
        nearest = max(v.bit_count() for v, ok in listing)
        found = max(
            trial["programs"][k].bit_count() for m, k, d in trial["arms"]["record"]["chain"]
        )
        reachable = any(ok for _, ok in listing)
        summary.update(
            cases=1,
            programs=len(listing),
            original=int(exact is not None),
            reachable=int(reachable),
            public=int(nearest == 48),
            nearest_seen=int(nearest == found),
        )
        print(key, len(listing), found, nearest, "attainable" if reachable else "missing")
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path)
    args = p.parse_args()
    public, grade = read_gz(PUBLIC), read_gz(GRADE)
    require(sha(public) == FROZEN and sha(grade) == VERIFIED, "previous comparison")
    recount(public, grade)
    if args.run:
        write(args.run, enumerate_cases(public))
    result = read_gz(args.run or OUT)
    if not args.run:
        require(sha(result) == SEAL, "published table")
    print(sha(result), review(public, result), charge(result["cost"]))
