"""Recount the two receiver searches, including every charged control and unavailable program."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_alignment import duration
from .verify_fresh import RESULTS, read_gz, write

PUBLIC = RESULTS / "receiver-search.json.gz"
PLANS = {
    "12489": "b0706f895e450b99e902ade3c0a62db31631e2bc53a034abe7765f4323dae196",
    "14034": "1cb545a8e749e496e75a44b49ae97f0ff21a3e80601bb678ee14a99fafee33bf",
}
METHODS = [
    "select",
    "whole",
    "adaptive",
    "paired",
    "frozen",
    "greedy",
    "consensus",
    "additive",
    "evolve",
    "random",
    "propagate",
    "compose",
]


def charge(data):
    require(
        data.keys() == {"cpu", "seconds"} and all(duration(x) for x in data.values()),
        "invalid timing",
    )
    return Counter(data)


def pack(folder):
    data = {}
    for case in PLANS:
        root = folder / case
        plan = read(root / "lift/plan.json")
        table = {f.stem: read(f) for f in (root / "public").glob("*.json")}
        for key in {p["tree"] for p in plan["reasons"].values()}:
            require(key not in table, "unexpected overlap with control")
            table[key] = read(root / "lift" / (key + ".json"))
        data[case] = {
            "pool": read(root / "pin.json"),
            "acquisition": read(root / "acquisition.json"),
            "contract": read(root / "decisions/pin.json"),
            "controls": {
                f.stem: read(f) for f in (root / "decisions").glob("*.json") if f.stem != "pin"
            },
            "plan": plan,
            "design": read(root / "lift/timing.json"),
            "measurements": table,
        }
    return data


def verify(data):
    require(data.keys() == PLANS.keys(), "wrong task set")
    return {case: verify_case(case, row) for case, row in data.items()}


def verify_case(case, row):
    pool, contract, plan = row["pool"], row["contract"], row["plan"]
    table = row["measurements"]
    names = contract["names"]
    require(
        sha(plan) == PLANS[case]
        and sha(pool) == plan["task"] == contract["pool"]
        and pool["case"] == case
        and len(pool["pool"]) == 30
        and pool["fixture"] == sha((ROOT / "fixtures/receiver_cases.py").read_bytes()),
        "task or proposal changed",
    )
    require(
        contract["methods"] == METHODS
        and contract["seed"] == 378
        and contract["budget"] == 8
        and names == sorted(set(names))
        and len(names) == pool["task"]["checks"]
        and row["controls"].keys() == set(METHODS)
        and contract["driver"] == sha((ROOT / "receiver_search.py").read_bytes())
        and all(sha((ROOT / p).read_bytes()) == v for p, v in plan["drivers"].items()),
        "different planner",
    )
    eligible = [r["tree"] for _, r in sorted(pool["pool"].items()) if "tree" in r]
    initial = list(dict.fromkeys([pool["base"], *eligible]))
    require(
        len(eligible) == 19
        and initial == pool["trees"]
        and len(initial) == pool["task"]["distinct"] + 1
        and plan["observations"] == sha({k: table[k] for k in initial}),
        "changed initial evidence",
    )
    cost = {}
    scores = {}
    for k, r in table.items():
        require(k == r["tree"] and len(k) == len(r["patch"]) == len(r["log"]) == 64, "bad identity")
        cost[k] = charge(r["charge"])
        require(all(duration(r[f]) and cost[k][f] >= r[f] for f in cost[k]), "impossible timing")
        if "checks" not in r:
            require(
                r["error"] == "load" and isinstance(r["exception"], str),
                "unclassified execution failure",
            )
            scores[k] = None
            continue
        checks = r["checks"]
        require(
            "error" not in r
            and checks.keys() == set(names)
            and all(type(b) is bool for b in checks.values())
            and all(not checks[n] for n in r["errors"]),
            "invalid public check",
        )
        scores[k] = sum(checks.values())
    require(
        scores[initial[0]] is not None and all(scores[t] != len(names) for t in initial),
        "input already passed",
    )
    accounted = set()
    methods = {}

    def summarize(trace, planning):
        accounted.update(trace)
        total = charge(row["acquisition"]) + charge(planning)
        for t in trace:
            total.update(cost[t])
        return {
            "count": len(trace),
            "unavailable": sum(scores[t] is None for t in trace),
            "best": max(scores[t] or 0 for t in trace),
            "cost": total,
            "passing": [t for t in trace if scores[t] == len(names)],
        }

    for name, r in row["controls"].items():
        trace = r["trace"]
        require(
            trace[: len(initial)] == initial
            and len(set(trace)) == len(trace) == len(initial) + r["attempts"]
            and 0 <= r["attempts"] <= (0 if name == "select" else 8),
            "wrong budget or input order",
        )
        outcome = summarize(trace, r["planning"])
        status = (
            "recovered"
            if outcome["passing"]
            else "inconclusive"
            if outcome["unavailable"]
            else "budget"
            if r["attempts"] == 8 or name == "select"
            else "no_proposal"
        )
        require(
            r["status"] == status and r["winner"] == (outcome["passing"] or [None])[0],
            "decision inconsistent with measurements",
        )
        methods[name] = {**outcome, "status": status}

    reasons = plan["reasons"]
    require(
        reasons["pool"]["tree"] == reasons["base"]["tree"] == reasons["single"]["tree"],
        "lost simpler tie",
    )
    require(
        set(reasons["pool"]["votes"]) <= set(eligible)
        and reasons["single"]["donor"] in reasons["pool"]["votes"],
        "invalid donor",
    )
    charge(row["design"]["planning"])
    for label, recipe in reasons.items():
        key = recipe["tree"]
        require(key not in initial and recipe["patch"] == table[key]["patch"], "changed candidate")
        # All alternative proposals were generated in one invocation. Charge the
        # entire design and setup to each arm as a conservative common cost.
        methods["rule-" + label] = summarize(initial + [key], row["design"]["prepare"])
    require(accounted == table.keys(), "unaccounted program")
    return {
        "inputs": len(initial) - 1,
        "unique": len(table),
        "unavailable": sum(v is None for v in scores.values()),
        "passes": sorted(k for k, v in scores.items() if v == len(names)),
        "all_queries": sum(cost.values(), Counter()),
        "methods": methods,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    if a.pack:
        data = pack(a.pack)
        verify(data)
        write(a.public, data)
    data = read_gz(a.public)
    results = verify(data)
    if a.json:
        print(json.dumps(results, indent=2))
        return
    print("Canonical selection", sha(data))
    for case, r in results.items():
        print(case, {k: v for k, v in r.items() if k != "methods"})
        for name, m in r["methods"].items():
            print(
                name,
                m["count"],
                m["best"],
                m["unavailable"],
                round(m["cost"]["seconds"], 2),
                round(m["cost"]["cpu"], 2),
            )


if __name__ == "__main__":
    main()
