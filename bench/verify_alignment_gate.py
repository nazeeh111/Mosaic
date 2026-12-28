"""Reconstruct independent outcomes and costs for the sealed alignment panel."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require
from .verify_alignment import PUBLIC, RESULTS, duration, read_gz, verify
from .verify_fresh import verify_grade, write

OUTPUT = RESULTS / "alignment-grades.json.gz"


def folder(path):
    return {
        p.stem: {k: v for k, v in read(p).items() if k != "tail"}
        for p in sorted(path.glob("*.json"))
    }


def pack(root, public):
    rows = {c: folder(root / ("class_aware" if c == "11138" else "gates") / c) for c in public}
    return {"cases": rows, "initial": folder(root / "gates/11138")}


def check_cost(r):
    require(duration(r["seconds"]) and duration(r["cpu"]), "invalid charge")


def totals(data):
    t = Counter()
    for name, r in data.items():
        if name == "identity":
            continue
        if name.endswith("-setup"):
            setup = r
        else:
            check_cost(r)
            require(
                duration(r["elapsed"])
                and duration(r["child_cpu"])
                and r["elapsed"] >= r["seconds"]
                and r["child_cpu"] + 1e-5 >= r["cpu"],
                "execution time",
            )
            t.update(executions=1, elapsed=r["elapsed"], cpu=r["child_cpu"])
            setup = r.get("checkout")
        if setup:
            check_cost(setup)
            t.update(setup=setup["seconds"], setup_cpu=setup["cpu"])
    return t


def verdict(row, plan):
    grade = verify_grade(row, plan)
    if row.get("error"):
        return None
    require(not set(row["failed"]) & set(row["skipped"]), "failed skip")
    classes = row.get("class_skips", {})
    for name, ids in classes.items():
        expected = sorted(
            k for k in row["labels"] if name == f"setUpClass ({k.rpartition('.')[0]})"
        )
        require(ids and ids == expected and set(ids) <= set(row["skipped"]), "class skip")
    if row["failed"]:
        events = row["events"]
        require(
            events.get("failures", 0) + events.get("errors", 0) >= len(row["failed"])
            and events.get("skipped", 0) + sum(len(v) - 1 for v in classes.values())
            == len(row["skipped"]),
            "event counts",
        )
    return grade


def check(data, public):
    _, methods = verify(public)
    require(data["cases"].keys() == public.keys(), "missing case")
    refs = read(ROOT / "alignment-references.json")
    summary = {}
    all_costs = Counter()
    for c, raw in data["cases"].items():
        source = public[c]
        pool = source["identity"]["pool"]
        decisions = source["public"]["methods"]
        meta = raw["identity"]
        require(
            meta["case"] == c
            and meta["measurement"] == source["seal"]
            and meta["test_change"] == refs[c],
            "wrong grade identity",
        )
        plan = meta["plan"]
        require(plan["targets"] and set(plan["targets"]) <= set(plan["names"]), "target map")
        nominees = {v["winner"] for v in decisions.values()} - {None}
        require(nominees <= set(pool["inputs"]), "not an input nomination")
        headers = {
            "identity",
            "negative",
            "positive",
            "public-reference",
            "controls-setup",
            "grade-setup",
        }
        require(
            raw.keys() == headers | set(pool["inputs"]) | {"repeat-" + k for k in nominees},
            "incomplete executions",
        )
        positive, negative = raw["positive"], raw["negative"]
        reference = raw["public-reference"]
        require(
            negative["tree"] == pool["base"]
            and positive["tree"] == reference["tree"]
            and positive["patch"] == reference["patch"]
            and positive["tree"] != negative["tree"],
            "control identity",
        )
        ref = reference["checks"]
        require(
            sorted(ref) == source["public"]["names"] and all(type(v) is bool for v in ref.values()),
            "public reference",
        )
        eligible = (
            verdict(negative, plan) is False
            and verdict(positive, plan) is True
            and all(ref.values())
        )
        # Always validate both controls, including interrupted calibrations.
        for row in (negative, positive):
            verdict(row, plan)
        require(
            any(negative["labels"][k] in plan["targets"] for k in negative["failed"]),
            "no negative target",
        )
        require(
            not positive["failed"] and positive["skipped"] == negative["skipped"],
            "different controls",
        )
        outcomes = {}
        for k in pool["inputs"]:
            row = raw[k]
            require(
                row["tree"] == k and row["patch"] == source["public"]["observations"][k]["patch"],
                "different input",
            )
            outcomes[k] = verdict(row, plan)
        repeat = {}
        for k in nominees:
            row = raw["repeat-" + k]
            require(row["tree"] == k and row["patch"] == raw[k]["patch"], "different repeat")
            repeat[k] = verdict(row, plan)
        for arm, d in decisions.items():
            answer = d["winner"]
            if not eligible or None in outcomes.values():
                status = "invalid_control"
            elif answer is None:
                status = (
                    "unresolved"
                    if any(
                        source["public"]["observations"][r["tree"]]["bits"] is None
                        for r in d["trace"]
                    )
                    else "missed"
                )
            else:
                status = "accepted_input" if outcomes[answer] and repeat[answer] else "rejected"
            methods[arm][status] += 1
        cost = totals(raw)
        all_costs.update(cost)
        summary[c] = {
            "calibrated": eligible,
            "methods": len(plan["names"]),
            "targets": len(plan["targets"]),
            "skips": len(negative["skipped"]),
            "inputs": len(outcomes),
            "passes": sum(v is True for v in outcomes.values()),
            "failed": sum(v is False for v in outcomes.values()),
            "unknown": sum(v is None for v in outcomes.values()),
            "repeated": list(repeat.values()),
            "reference_misses": [k for k, v in ref.items() if not v],
            "cost": dict(cost),
        }
    earlier = data["initial"]
    require(
        earlier.keys() == {"identity", "negative", "positive", "public-reference", "controls-setup"}
        and earlier["identity"]["plan"] == data["cases"]["11138"]["identity"]["plan"]
        and all(earlier[n].get("error") for n in ("positive", "negative")),
        "initial class skips",
    )
    for n in ("positive", "negative", "public-reference"):
        require(earlier[n]["tree"] == data["cases"]["11138"][n]["tree"], "changed calibration")
    require(
        earlier["public-reference"]["checks"]
        == data["cases"]["11138"]["public-reference"]["checks"],
        "changed public control",
    )
    prior = totals(earlier)
    return summary, methods, all_costs, prior


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--file", type=Path, default=OUTPUT)
    args = p.parse_args()
    public = read_gz(PUBLIC)
    data = pack(args.pack, public) if args.pack else read_gz(args.file)
    summary, methods, all_costs, prior = check(data, public)
    if args.pack:
        write(args.file, data)
    for c, item in summary.items():
        print(c, item)
    print("grades", all_costs, "initial controls", prior)
    for arm, row in methods.items():
        print(
            arm,
            *(
                row[k]
                for k in ("accepted_input", "rejected", "missed", "unresolved", "invalid_control")
            ),
            round(row["wall"] + all_costs["elapsed"] + all_costs["setup"], 2),
            round(row["cpu"] + all_costs["cpu"] + all_costs["setup_cpu"], 2),
        )


if __name__ == "__main__":
    main()
