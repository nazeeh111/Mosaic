"""Recompute pre-grade decisions and costs from raw, local public-test observations."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evidence import read, require, save, sha
from .pcrr_controls import LOCK, controls, pairs, public, roster
from .pcrr_search import BASELINES, BUDGET, SEED, check
from .sources import apply
from .study import patch

METHODS = (*BASELINES, "structure", "cuts")


def cost(rows):
    return {
        "calls": len(rows),
        **{k: round(sum(r[k] for r in rows), 6) for k in ("wall", "cpu")},
    }


def score(record, case, directory, table, mapping, controls, trees):
    path = directory / case / record["donor"]
    a, b = controls
    method = record["method"]
    n = len(mapping)
    trace = record["trace"]
    require(
        (record["base"], record["donor"], record["checks"], record["roster"])
        == (a, b, n, sha(mapping))
        and record["seed"] == SEED
        and record["budget"] == BUDGET,
        "public inputs",
    )
    require([r["tree"] for r in trace[:2]] == [a, b], "missing endpoint")
    observed = set()
    trials = []
    calls = []
    chosen = None
    unknown = 0
    profiles = 0
    calibrated = True
    for j, row in enumerate(trace):
        key, oid = row["call"], row["tree"]
        data = read(path.parent / "calls" / (key + ".json"))
        raw = data["result"]
        require(
            data["identity"] == key
            and data["tree"] == oid
            and raw["time"] == row["time"]
            and check(raw, mapping, trees[a]) == row["passed"],
            "call differs",
        )
        require(key not in calls and chosen is None, "extra call")
        calls.append(key)
        entry = {
            "tree": oid,
            "profile": row["role"] == "profile",
            "passed": row["passed"],
            **row["time"],
        }
        require(table.setdefault(key, entry) == entry, "ambiguous charge")
        if j < 2:
            require(row["role"] == "input", "control missing")
            calibrated &= row["passed"] is not None and raw["passed"] == controls[oid]
        elif row["role"] == "profile":
            profiles += 1
            require(
                profiles == 1
                and method == "cuts"
                and oid == b
                and row["passed"] == trace[1]["passed"]
                and sha(raw["profile"]) == record["extra"]["profile"],
                "profile identity",
            )
        else:
            require(row["role"] == "proposal" and oid not in {a, b} | observed, "duplicate trial")
            observed.add(oid)
            trials.append(sha(row["decision"]))
            unknown += row["passed"] is None
            if row["passed"] == (1 << n) - 1:
                chosen = oid
    require(record["status"] == ("ready" if calibrated else "public_mismatch"), "controls")
    require(len(trials) <= BUDGET and chosen == record["answer"], "wrong public nominee")
    patch_id = record["patch"]
    if chosen:
        delta = (path / (chosen + ".patch")).read_bytes()
        tree = apply(trees[a], delta.decode())
        require(
            sha(delta) == patch_id and patch(trees[a], tree) == delta and sha(tree) == chosen,
            "selected patch",
        )
    else:
        require(patch_id is None, "unearned patch")
    return {
        "status": record["status"],
        "answer": chosen,
        "patch": patch_id,
        "calls": calls,
        "planner": record["planner"],
        "trials": trials,
        "unknown": unknown,
        "profiles": profiles,
        "syntax": len(record["syntax"]),
        "decisions": sha([record["extra"], record["syntax"], trials]),
    }


def decisions(folder):
    tasks = roster(folder / "data")
    search = folder / "search"
    output = []
    entries = {}
    for key in sorted(LOCK):
        st, _, common, trees, rows = controls(folder, key, tasks[key])
        a = st["base"]
        for oid, ids, c in pairs(st, rows, tasks[key]):
            if c["status"] != "reproduced":
                continue
            _, labels, expected = public(common, c, rows[a], rows[oid])
            results = {}
            for method in METHODS:
                r = read(search / key / oid / (method + ".json"))
                require(r["donor"] == oid and r["method"] == method, "wrong assignment")
                results[method] = score(
                    r, key, search, entries, labels, {a: expected[0], oid: expected[1]}, trees
                )
            output.append(
                {
                    "case": key,
                    "versions": ids,
                    "base": a,
                    "donor": oid,
                    "public": len(labels),
                    "reserve": len(rows[a]["passed"]) - len(labels),
                    "methods": results,
                }
            )
    actual = {p.stem for p in search.glob("*/calls/*.json")}
    require(actual == entries.keys(), "orphaned observations")
    require(len(output) == 25 and len({r["case"] for r in output}) == 18, "cohort")
    return {
        "assignments": output,
        "calls": entries,
        "summary": summarize(output, entries),
        "unique_cost": cost(list(entries.values())),
    }


def summarize(assignments, entries):
    result = {}
    for method in METHODS:
        rows = [item["methods"][method] for item in assignments]
        stats = cost([entries[key] for row in rows for key in row["calls"]])
        winners = [x for x in assignments if x["methods"][method]["answer"]]
        result[method] = {
            "nominees": len(winners),
            "issues": len({x["case"] for x in winners}),
            "submissions": sum(len(x["versions"]) for x in winners),
            "calibrated": sum(row["status"] == "ready" for row in rows),
            "trials": sum(len(row["trials"]) for row in rows),
            "empty": sum(not row["trials"] for row in rows),
            **{k: sum(r[k] for r in rows) for k in ("unknown", "syntax", "profiles")},
            "process": stats,
            "planner": {k: round(sum(r["planner"][k] for r in rows), 6) for k in ("wall", "cpu")},
        }
    return result


def persist(file, data):
    if file.exists():
        require(read(file) == data, "published record changed")
    else:
        save(file, data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    report = decisions(args.root.resolve())
    persist(args.output, report)
    for name, result in report["summary"].items():
        print(name, result)
    print("physical", report["unique_cost"], sha(report))
