"""Recount the pinned paired experiment, including abstentions and full process costs."""

from __future__ import annotations

import argparse
import statistics
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .pcrr_controls import roster
from .pcrr_decisions import METHODS, cost, persist, summarize
from .pcrr_gate import FROZEN, SEAL, work

CONTROLS = read(ROOT / "results/pcrr/controls.json")


def passed(records):
    return len(records) == 2 and all(r["failed"] == 0 for r in records)


def collect(folder, dest):
    tasks = roster(folder / "data")
    cases = {}
    for key in sorted({a["case"] for a in FROZEN["assignments"]}):
        expected, records = work(folder, dest, key, tasks[key], replay=True)
        summary = cases[key] = {}
        for oid, observations in records.items():
            answers = summary[oid] = []
            for row in observations:
                actual = row.get("passed")
                answers.append(
                    {
                        "failed": len(row["failures"]) if actual else None,
                        "verdicts": sha(actual) if actual else None,
                        "error": sha(row["error"]) if "error" in row else None,
                        "time": row["time"],
                        "total": row["total"],
                    }
                )
                if oid in expected and actual != expected[oid]["passed"]:
                    print("control mismatch", key, oid[:8])
        require(
            sum(len(v) for v in summary.values()) == len(list((dest / key).glob("*.json"))),
            "unbilled disk result",
        )
    return cases


def check_public():
    entries = FROZEN["calls"]
    assignments = FROZEN["assignments"]
    require(FROZEN["summary"] == summarize(assignments, entries), "summary changed")
    require(FROZEN["unique_cost"] == cost(list(entries.values())), "physical charges")
    selected = set()
    for item in assignments:
        c = CONTROLS["cases"][item["case"]]
        donor = c["versions"][item["donor"]]
        require(
            item["base"] == c["base"]
            and item["versions"] == donor["states"]
            and donor["status"] == "reproduced"
            and item["public"] + item["reserve"] == c["checks"]
            and item["reserve"] == donor["reserve"] > 0
            and item["public"] == donor["public"] > 1
            and set(item["methods"]) == set(METHODS),
            "paired assignment",
        )
        target = (1 << item["public"]) - 1
        for rec in item["methods"].values():
            require(len(set(rec["calls"])) == len(rec["calls"]), "duplicate charge")
            selected.update(rec["calls"])
            first, second, *rest = (entries[k] for k in rec["calls"])
            require(
                [first["tree"], second["tree"]] == [item["base"], item["donor"]]
                and not first["profile"]
                and not second["profile"]
                and first["passed"] < target
                and second["passed"] < target
                and first["passed"] | second["passed"] == target
                and rec["status"] == "ready",
                "not opposing",
            )
            traces = [x for x in rest if x["profile"]]
            candidates = [x for x in rest if not x["profile"]]
            require(
                len(traces) == rec["profiles"] <= 1
                and all(
                    x["tree"] == item["donor"] and x["passed"] == second["passed"] for x in traces
                ),
                "profile",
            )
            require(
                len({x["tree"] for x in candidates}) == len(candidates) == len(rec["trials"]) <= 8
                and all(x["tree"] not in (item["base"], item["donor"]) for x in candidates)
                and sum(x["passed"] is None for x in candidates) == rec["unknown"],
                "proposal budget",
            )
            green = [x["tree"] for x in candidates if x["passed"] == target]
            require(
                (not green and rec["answer"] is rec["patch"] is None)
                or (green == [rec["answer"]] == [candidates[-1]["tree"]] and rec["patch"]),
                "stopping decision",
            )
    require(selected == entries.keys(), "orphans")


def tally(cases):
    check_public()
    entries = FROZEN["calls"]
    assignments = FROZEN["assignments"]
    calibrated = {}
    control, grade = [], []
    for key in {item["case"] for item in assignments}:
        group = [item for item in assignments if item["case"] == key]
        ids = {item["base"] for item in group} | {item["donor"] for item in group}
        answers = {r["answer"] for item in group for r in item["methods"].values() if r["answer"]}
        table = cases[key]
        require(table.keys() == ids | answers and not ids & answers, "changed gate")
        c = CONTROLS["cases"][key]
        for oid in ids:
            expected = c if oid == c["base"] else c["versions"][oid]
            (row,) = table[oid]
            calibrated[oid] = row["verdicts"] == expected["verdicts"]
            control.append(row["total"])
        for oid in answers:
            obs = table[oid]
            require(len(obs) == 1 + int(obs[0]["failed"] == 0), "missing repeat")
            for trial in obs:
                require((trial["error"] is None) == (trial["failed"] is not None), "unscored trial")
                if trial["failed"] == 0:
                    require(trial["verdicts"] and not trial["error"], "missing pass")
                grade.append(trial["total"])
    methods = {}
    for method in METHODS:
        wins = []
        misses = []
        rejected = []
        totals = []
        grading = []
        at = {str(i): 0 for i in (1, 2, 4, 8)}
        for item in assignments:
            rec = item["methods"][method]
            public = cost([entries[k] for k in rec["calls"]])
            post = []
            if oid := rec["answer"]:
                checks = cases[item["case"]][oid]
                post = [r["total"] for r in checks]
                grading.extend(post)
                if passed(checks) and all(calibrated[item[k]] for k in ("base", "donor")):
                    wins.append(item)
                    for n in at:
                        at[n] += len(rec["trials"]) <= int(n)
                else:
                    rejected.extend(item["versions"])
            else:
                misses.extend(item["versions"])
            totals.append(cost([rec["planner"], public, *post]))
        wall = sorted(r["wall"] for r in totals)
        methods[method] = {
            "accepted": len(wins),
            "issues": sorted({x["case"] for x in wins}),
            "states": sorted(n for x in wins for n in x["versions"]),
            "rejected": sorted(rejected),
            "misses": sorted(misses),
            "by_budget": at,
            "judging": cost(grading),
            "total": {k: round(sum(row[k] for row in totals), 6) for k in ("wall", "cpu")},
            "median_wall": statistics.median(wall),
        }
    return {
        "control_mismatches": sorted(k for k, v in calibrated.items() if not v),
        "disk_controls": cost(control),
        "disk_grades": cost(grade),
        "methods": methods,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, nargs="?")
    p.add_argument("--output", type=Path, default=ROOT / "results/pcrr/grades.json")
    args = p.parse_args()
    if args.source:
        folder = args.source.resolve()
        grades = collect(folder, folder / "disk-a")
        persist(args.output, {"decisions": SEAL, "cases": grades, "summary": tally(grades)})
    report = read(args.output)
    require(
        report["decisions"] == SEAL and report["summary"] == tally(report["cases"]), "grade report"
    )
    info = report["summary"]
    print({k: v for k, v in info.items() if k != "methods"})
    for name, row in info["methods"].items():
        print(
            name,
            row["accepted"],
            len(row["issues"]),
            len(row["states"]),
            row["rejected"],
            row["by_budget"],
            row["total"],
            row["median_wall"],
        )
