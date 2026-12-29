"""Compare the sealed SymPy decisions to both versions of the upstream checks."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from .evidence import read, require, sha
from .excerpt_compare import FILE, verify
from .excerpt_grade import CHECKS, GATE, NEW, TEST_SHA
from .verify_distance import cost

GRADE = FILE.with_name("excerpt-grade.json")
NAMES = ("base", "terminal", "candidate", "reference")


def pack(root):
    public = read(root / "sealed.json" if (root / "sealed.json").exists() else FILE)
    ref = root / "reference"
    return {
        "seal": sha(public),
        "gate": sha(GATE.read_bytes()),
        "upstream": NEW,
        "tests": TEST_SHA,
        "setup": read(root / "setup.json"),
        "reference": {k: read(ref / (k + ".json")) for k in ("acceptance", "public")},
        "previous": {k: read(ref / ("prior-" + k + ".json")) for k in NAMES},
        "certification": read(root / "excerpt/certify.json"),
    }


def check(data, public):
    require(
        data["seal"] == sha(public)
        and data["gate"] == sha(GATE.read_bytes())
        and data["upstream"] == NEW
        and data["tests"] == TEST_SHA,
        "inputs changed",
    )
    verify(public)
    job = public["excerpt"]
    receipt = data["certification"]["data"]
    oracle = data["reference"]
    expected = {k: True for k in CHECKS}
    rejected = {**expected, "test_subs_CondSet": False}
    require(
        oracle["acceptance"]["checks"] == expected
        and set(oracle["public"]["checks"]) == {"image", "outside", "positive", "pending"}
        and all(oracle["public"]["checks"].values())
        and oracle["acceptance"]["tree"] == oracle["public"]["tree"],
        "bad positive controls",
    )
    require(
        receipt["report"] == job["report"]
        and receipt["passed"]
        and receipt["status"] == "passed"
        and receipt["excerpt_match"]
        and receipt["new_over_failed_pool"] is False
        and not receipt["votes"],
        "wrong recovery claim",
    )
    require(len(receipt["inputs"]) == 1 and len(receipt["confirmations"]) == 2, "missing replays")
    attempts = [receipt["base"], receipt["inputs"][0], *receipt["confirmations"]]
    ids = [job["base"], job["submission"], job["projection"], job["projection"]]
    for i, (row, t) in enumerate(zip(attempts, ids, strict=True)):
        require(
            row["tree"] == t
            and row["error"] is None
            and row["passed"] is (i >= 2)
            and row["checks"] == (expected if i >= 2 else rejected)
            and math.isfinite(row["seconds"])
            and row["seconds"] > 0,
            "gate mismatch",
        )
    old = data["previous"]
    for i, (k, t) in enumerate(zip(NAMES, [*ids[:3], oracle["acceptance"]["tree"]], strict=True)):
        require(
            old[k]["tree"] == t and old[k]["checks"] == (rejected if i >= 2 else expected),
            "earlier check mismatch",
        )
    # Credit the prior known deletion and every other method the same
    # measured cost of each query. Do not price a missed search as a solve.
    for key, group in public.items():
        setup = (
            cost(data["setup"]["cost"])
            + cost(group["commands"]["capture"])
            + cost(group["commands"]["init"])
        )
        for method, plan in group["plans"].items():
            source = group["trials"]
            times = [(source.get(t) or job["trials"][t])["seconds"] for t in plan["trees"]]
            if plan["answer"]:
                times += job["repeat"]
                accept = sum(r["seconds"] for r in attempts)
            else:
                times += public["plain"]["repeat"]
                accept = 0
            print(
                "checks",
                key,
                method,
                len(times),
                round(sum(times), 2),
                "acceptance",
                round(accept, 2),
                "plan CPU",
                round(cost(plan["plan"])["cpu"], 4),
            )
        total = sum((cost(c) for c in group["commands"].values()), cost(data["setup"]["cost"]))
        if key == "excerpt":
            total += cost(data["certification"]["cost"])
        print(key, "setup and CLI", dict(total), "preparation and import", dict(setup))
    print("reference", dict(sum((cost(v["cost"]) for v in oracle.values()), Counter())))
    print("original suite", dict(sum((cost(v["cost"]) for v in old.values()), Counter())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--public", type=Path, default=FILE)
    parser.add_argument("--file", type=Path, default=GRADE)
    args = parser.parse_args()
    data = pack(args.pack) if args.pack else read(args.file)
    check(data, read(args.public))
    if args.pack:
        with args.file.open("x") as dst:
            print(json.dumps(data, indent=2, sort_keys=True, allow_nan=False), file=dst)
