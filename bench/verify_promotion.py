"""Derive public nominations and test charges for the representation experiment."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evidence import require, sha
from .rebuild_promotion import PUBLIC, RESULTS, record
from .verify_alignment import duration, read_gz
from .verify_alignment_gate import totals

ARMS = {"select", "adaptive", "greedy", "whole", "random", "merge"}
MOVES = {"joint", "override", "dispatch", "provider", "single", "single-dispatch"}
CHECKS = [
    "product",
    "reverse",
    "asymmetric",
    "superset",
    "disjoint",
    "interval",
    "symmetry",
    "equal",
    "explicit",
]
GRADE = RESULTS / "promotion-grades.json.gz"


def public(data):
    require(sha({k: v for k, v in data.items() if k != "seal"}) == data["seal"], "changed seal")
    old = record()
    pin = data["identity"]
    panel = old["expanded"]
    cohort = sorted({r["tree"] for r in old["pool"].values() if "tree" in r})
    require(
        pin["base"] == panel["base"]
        and pin["inputs"] == cohort
        and len(cohort) == 18
        and pin["study"] == sha(old)
        and pin["checks"] == CHECKS
        and pin["python"].startswith("3.11."),
        "public task",
    )
    known = [pin["base"], *cohort]
    old_bits = {row["tree"]: row["bits"] for row in panel["probes"]}
    runs = data["runs"]
    for k, r in runs.items():
        require(r["tree"] == k and len(r["patch"]) == 64, "wrong tree")
        if r.get("error"):
            require(k not in known and r["bits"] is None, "unknown public input")
            continue
        checks = r["checks"]
        require(
            r["exit"] == 0
            and checks.keys() == set(CHECKS)
            and all(type(v) is bool for v in checks.values())
            and r["bits"] == sum(1 << i for i, q in enumerate(CHECKS) if checks[q])
            and r["exceptions"].keys() <= {q for q, v in checks.items() if not v},
            "public labels",
        )
        if k in known:
            require(
                r["patch"] == panel["gates"][k]["patch"]
                and r["bits"] & 63 == old_bits[k]
                and not checks["equal"],
                "submitted checks changed",
            )
    require(set(data["decisions"]) == ARMS, "missing strategy")
    plan = data["plan"]
    variants = plan["proposals"]
    require(variants.keys() == MOVES and len(set(variants.values()) - set(known)) == 6, "ablation")
    route = plan["route"]
    roles = {"provider", "override", "use"}
    contributors = {route[k] for k in roles}
    alone = plan["alone"]
    require(
        len(contributors) == 3
        and contributors <= set(cohort)
        and all(
            route[k] == alone[k]
            for k in (
                "provider",
                "origin",
                "target",
                "conversion",
                "registry",
                "dispatch",
                "path",
                "decorator",
            )
        )
        and all(alone[k] is None for k in ("override", "operation", "use", "method")),
        "different representation",
    )
    used = set()
    results = {}

    def charge(name, ids, planning, planning_cpu):
        require(
            ids[: len(known)] == known
            and len(ids) == len(set(ids))
            and len(ids) - len(known) <= 8
            and duration(planning)
            and duration(planning_cpu),
            "different budget",
        )
        hits = [k for k in ids if runs[k]["bits"] == (1 << len(CHECKS)) - 1]
        require(not hits or hits == [ids[-1]], "unreported public hit")
        used.update(ids)
        costs = totals({k: runs[k] for k in ids})
        results[name] = {
            "winner": hits[0] if hits else None,
            "unavailable": sum(runs[k]["bits"] is None for k in ids),
            "executions": len(ids),
            "seconds": costs["elapsed"] + planning,
            "cpu": costs["cpu"] + planning_cpu,
        }

    for name, row in data["decisions"].items():
        ids = [v["tree"] for v in row["trace"]]
        require(
            [v["role"] for v in row["trace"]]
            == ["base"] + ["input"] * len(cohort) + ["search"] * (len(ids) - len(known)),
            "wrong role",
        )
        charge(name, ids, row["planning"], row["planning_cpu"])
        require(row["winner"] == results[name]["winner"], "selection")
        if name == "select":
            require(ids == known, "unexpected selection attempt")
    for name, key in variants.items():
        prefix = "" if name in {"joint", "override"} else "alone_"
        charge(
            name,
            [*known, key],
            plan[prefix + "planning"],
            plan[prefix + "cpu" if prefix else "planning_cpu"],
        )
    require(used == runs.keys(), "unreported program")
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--file", type=Path, default=PUBLIC)
    args = p.parse_args()
    data = read_gz(args.file)
    results = public(data)
    for method, row in sorted(results.items()):
        print(
            method,
            row["executions"],
            row["unavailable"],
            (row["winner"] or "miss")[:8],
            round(row["seconds"], 2),
            round(row["cpu"], 2),
        )
    print("distinct programs", dict(totals(data["runs"])))


if __name__ == "__main__":
    main()
