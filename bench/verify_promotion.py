"""Derive public nominations and test charges for the representation experiment."""

from __future__ import annotations

import argparse
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import ROOT, require, sha
from .rebuild_promotion import PUBLIC, RESULTS, record
from .verify_alignment import duration, read_gz
from .verify_alignment_gate import folder, totals
from .verify_fresh import write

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


def count_panel(record):
    """Reconstruct the finite reference independently of the observer."""
    table = record["answers"]
    encoded = (json.dumps(table, sort_keys=True, separators=(",", ":")) + "\n").encode()
    require(sha(encoded) == record["stdout"], "changed observer output")
    keys = set()
    totals = defaultdict(Counter)
    kinds = Counter()
    factors = {(1,), (2,), (1, 2)}
    grid = set(itertools.product((1, 2), repeat=2))
    for row in table["cases"]:
        a, b = map(tuple, row["factors"])
        require(a in factors and b in factors, "invalid Cartesian factor")
        p = set(itertools.product(a, b))
        f = {tuple(x) if isinstance(x, list) else x for x in row["explicit"]}
        shape = row["shape"]
        if shape == "grid":
            require(f <= grid, "invalid grid")
        else:
            element = {"unary": (1,), "scalar": 1, "triple": (1, 1, 1)}[shape]
            require(f in ({element}, p | {element}), "invalid tuple shape")
        keys.add((a, b, shape, frozenset(f)))
        kind = (
            "equal"
            if p == f
            else "proper_subset"
            if p < f
            else "proper_superset"
            if p > f
            else "incomparable"
        )
        require(kind == row["expected"] and len(row["observed"]) == 12, "shape or target drift")
        totals["relation"][kind] += 1
        for name, left, right in (("PF", p, f), ("FP", f, p)):
            reference = {
                "proper_subset": left < right,
                "proper_superset": left > right,
                "subset": left <= right,
                "superset": left >= right,
                "Eq": left == right,
                "Eq.simplify": left == right,
            }
            for test, expected in reference.items():
                label = name + "." + test
                status = row["observed"][label]
                category = status.split(":", 1)[0]
                if "_" in category:
                    category, answer = category.split("_")
                    require(
                        answer in ("true", "false")
                        and category == ("agree" if (answer == "true") == expected else "disagree"),
                        "wrong comparison",
                    )
                else:
                    require(category in ("error", "undecided", "unknown"), "unexpected verdict")
                totals[label][status] += 1
                kinds[category] += 1
    rewrites = table["rewrites"]
    require(
        len(keys) == len(table["cases"]) == 198
        and len(rewrites) == 9
        and {tuple(map(tuple, r["factors"])) for r in rewrites}
        == set(itertools.product(factors, repeat=2)),
        "incomplete panel",
    )
    totals["rewrite"].update(r["observed"] for r in rewrites)
    require(totals == table["counts"] and sum(kinds.values()) == 2376, "incorrect summary")
    return dict(kinds)


def validate_grades(data, grades):
    pin = grades["pin"]
    require(
        pin["public"] == data["seal"]
        and pin["python"] == data["identity"]["python"]
        and set(pin["drivers"])
        == {"oracle", "native", "promotion_grade", "fixtures/product_panel", "fixtures/promotion"}
        and all(sha((ROOT / (n + ".py")).read_bytes()) == h for n, h in pin["drivers"].items()),
        "grade inputs changed",
    )
    results = public(data)
    winners = sorted({v["winner"] for v in results.values()} - {None})
    require(len(winners) == 3, "different nominations")
    labels = {"base": data["identity"]["base"], "reference": grades["control-reference"]["tree"]}
    labels.update({prefix + "-" + k: k for k in winners for prefix in ("first", "repeat")})
    require(
        grades.keys()
        == {"pin", "control-reference"}
        | {s + "-" + k for s in ("upstream", "panel") for k in labels},
        "wrong execution roster",
    )
    ref = grades["control-reference"]
    require(
        ref["checks"] == {name: name != "explicit" for name in CHECKS} and not ref["exceptions"],
        "reference public",
    )
    tables = {}
    for label, key in labels.items():
        gate = grades["upstream-" + label]
        panel = grades["panel-" + label]
        require(
            gate["tree"] == panel["tree"] == key and gate["patch"] == panel["patch"],
            "mismatched grade",
        )
        require(
            gate["patch"] == (ref["patch"] if label == "reference" else data["runs"][key]["patch"]),
            "unexpected patch",
        )
        require(
            gate["executed"] == 5
            and not gate["skipped"]
            and not gate.get("build_failure")
            and gate["passed"] is (label == "reference")
            and gate["passed"] == (not gate["failed"] and not gate["errors"]),
            "uncalibrated grade",
        )
        if label == "base":
            require(
                set(gate["failed"]) == {"test_Eq", "test_issue_19378"} and not gate["errors"],
                "negative control",
            )
        elif label != "reference":
            require(
                gate["failed"] == ["test_Eq"] and gate["errors"] == ["test_issue_19378"],
                "different failures",
            )
        if label.startswith("repeat-"):
            require(
                panel["answers"] == grades["panel-first-" + key]["answers"], "unstable observations"
            )
        tables[label] = count_panel(panel)
    return tables, totals({k: v for k, v in grades.items() if k != "pin"})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--file", type=Path, default=PUBLIC)
    p.add_argument("--pack", type=Path)
    p.add_argument("--grades", type=Path, default=GRADE)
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
    if args.pack or args.grades.exists():
        grades = folder(args.pack) if args.pack else read_gz(args.grades)
        outcomes, cost = validate_grades(data, grades)
        if args.pack:
            write(args.grades, grades)
        for k, v in outcomes.items():
            print(k[:14], v)
        print("evaluation", dict(cost))


if __name__ == "__main__":
    main()
