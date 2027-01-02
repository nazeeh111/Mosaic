"""Seal all six methods, then grade only bytes matching a published decision."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .pcrr_controls import pairs, public, roster
from .pcrr_decisions import cost, persist
from .pcrr_observe import LOCK, controls, execute
from .pcrr_search import BUDGET, check
from .pcrr_transfer_search import METHODS
from .sources import apply
from .study import atomic, patch


def choose(root, calibration, search):
    tasks = roster(root / "data")
    observations = {}
    assignments = []
    actual = []
    controls_cost = []
    ineligible = {}
    for key in LOCK:
        state, _, programs, common, rows = controls(root, key, tasks[key], calibration, replay=True)
        for r in rows.values():
            controls_cost.append(r["time"])
        if not rows:
            ineligible.update(dict.fromkeys(state["states"], "no_prior"))
            continue
        a = state["base"]
        for oid, ids, findings in pairs(state, rows, tasks[key]):
            if findings["status"] != "reproduced":
                ineligible.update(dict.fromkeys(ids, findings["status"]))
                continue
            _, mapping, expect = public(common, findings, rows[a], rows[oid])
            folder = search / key / oid
            decision = {}
            for method in METHODS:
                record = read(folder / (method + ".json"))
                require(
                    (record["base"], record["donor"], record["method"]) == (a, oid, method)
                    and record["budget"] == BUDGET
                    and record["roster"] == sha(mapping),
                    "assignment",
                )
                calls = []
                queries = set()
                answer = None
                valid = True
                for j, log in enumerate(record["trace"]):
                    trial = log["tree"]
                    name = log["call"]
                    row = read(search / key / "calls" / (name + ".json"))
                    result = row["result"]
                    value = check(result, mapping, programs[a])
                    require(
                        row["tree"] == trial
                        and row["identity"] == name
                        and value == log["passed"]
                        and result["time"] == log["time"]
                        and name not in calls
                        and not answer,
                        "transfer observation",
                    )
                    if j < 2:
                        require(log["role"] == "input" and trial == (a, oid)[j], "input")
                        valid &= value is not None and result["passed"] == expect[j]
                    elif log["role"] == "proposal":
                        require(trial not in {a, oid} | queries, "duplicate")
                        queries.add(trial)
                        if value == (1 << len(mapping)) - 1:
                            answer = trial
                    else:
                        require(
                            log["role"] == "profile" and method in ("cuts", "points"), "profile"
                        )
                    item = {"tree": trial, "passed": value, "role": log["role"], **log["time"]}
                    if name not in observations:
                        actual.append(log["time"])
                    require(observations.setdefault(name, item) == item, "charge")
                    calls.append(name)
                require(
                    answer == record["answer"]
                    and len(queries) <= BUDGET
                    and (record["status"] == "ready") == valid
                    and (valid or len(calls) == 2),
                    "nomination",
                )
                if answer:
                    delta = (folder / (answer + ".patch")).read_bytes()
                    tree = apply(programs[a], delta.decode())
                    require(
                        sha(tree) == answer
                        and sha(delta) == record["patch"]
                        and patch(programs[a], tree) == delta,
                        "nominated bytes",
                    )
                decision[method] = {
                    "calls": calls,
                    "trials": len(queries),
                    "answer": answer,
                    "patch": record["patch"],
                    "decisions": sha(record),
                    "planner": record["planner"],
                    "syntax": len(record["syntax"]),
                    "status": (record.get("extra") or {}).get("end", record["status"]),
                }
            assignments.append(
                {
                    "case": key,
                    "ids": ids,
                    "base": a,
                    "donor": oid,
                    "checks": len(rows[a]["passed"]),
                    "public": len(mapping),
                    "labels": sha(rows[a]["labels"]),
                    "prior": len(tasks[key]["prior"]),
                    "new": len(tasks[key]["target"]),
                    "methods": decision,
                }
            )
    require(
        len(ineligible) + sum(len(item["ids"]) for item in assignments) == 11, "incomplete cohort"
    )
    require(
        observations.keys() == {p.stem for p in search.glob("*/calls/*.json")}, "orphaned charges"
    )
    return {
        "assignments": assignments,
        "ineligible": ineligible,
        "observations": observations,
        "calibration": cost(controls_cost),
        "physical": cost(actual),
    }


def grade(root, calibration, search, folder, *, replay=False):
    frozen = read(ROOT / "results/pcrr/transfer.json")
    tasks = roster(root / "data")
    checked = {}
    for item in frozen["assignments"]:
        key = item["case"]
        a, b = item["base"], item["donor"]
        st, repo, trees, common, controls_only = controls(
            root, key, tasks[key], calibration, replay=True
        )
        labels = controls_only[a]["labels"]
        require(
            a == st["base"] and b in trees and sha(labels) == item["labels"], "calibration changed"
        )
        output = folder / key
        output.mkdir(exist_ok=True, parents=True)
        grade = checked.setdefault(key, {})
        for decision in item["methods"].values():
            oid = decision["answer"]
            if not oid or oid in grade:
                continue
            raw = (search / key / b / (oid + ".patch")).read_bytes()
            tree = apply(trees[a], raw.decode())
            require(sha(tree) == oid and sha(raw) == decision["patch"], "changed submission")
            charges = grade[oid] = []
            for j in (1, 2):
                dest = output / (oid + "-" + str(j) + ".json")
                sig = sha([key, oid, common, decision["patch"], j])
                if not dest.exists():
                    require(not replay, "missing grade")
                    r = execute(repo, common, tree, physical=True)
                    atomic(dest, {"identity": sig, "result": r})
                data = read(dest)
                require(data["identity"] == sig, "grade identity")
                row = data["result"]
                value = check(row, labels, tree)
                charges.append(
                    {
                        "time": row["time"],
                        "verdicts": sha(row.get("passed")),
                        "failed": len(row["failed"]) if value is not None else None,
                    }
                )
                print(key, oid[:8], j, charges[-1]["failed"], flush=True)
                if value != (1 << len(labels)) - 1:
                    break
    return {"decisions": sha(frozen), "cases": checked, "summary": summarize(frozen, checked)}


def summarize(data, grades):
    stats = {}
    for method in METHODS:
        hits = []
        calls = []
        plans = []
        counts = Counter()
        for a in data["assignments"]:
            row = a["methods"][method]
            plans.append(row["planner"])
            for key in row["calls"]:
                receipt = data["observations"][key]
                calls.append(receipt)
                counts[receipt["role"]] += 1
                counts["unknown"] += receipt["passed"] is None
            oid = row["answer"]
            if oid:
                results = grades[a["case"]][oid]
                calls.extend(r["time"] for r in results)
                counts["gate"] += len(results)
                if len(results) == 2 and all(r["failed"] == 0 for r in results):
                    hits.extend(a["ids"])
                else:
                    counts["rejected"] += 1
            else:
                counts["missed"] += 1
        stats[method] = {
            "accepted": hits,
            "cost": cost(calls),
            "planner": cost(plans),
            "calls": dict(counts),
        }
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("seal", "grade", "replay"))
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    root = args.root.resolve()
    tx = root / "transfer"
    calibration = tx / "cal-3"
    search = tx / "search"
    if args.stage == "seal":
        evidence = choose(root, calibration, search)
        for a in evidence["assignments"]:
            print(
                a["case"], a["ids"], "nominees", [k for k, m in a["methods"].items() if m["answer"]]
            )
    else:
        evidence = grade(root, calibration, search, tx / "grade", replay=args.stage == "replay")
        print(evidence["summary"])
    persist(args.output, evidence)
