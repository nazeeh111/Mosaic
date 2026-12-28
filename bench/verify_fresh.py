"""Recalculate the five-issue decisions and costs from measurements using the standard library."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha

RESULTS = ROOT / "results"
TASKS = read(ROOT / "fresh.json")
PLANS = read(ROOT / "fresh-methods.json")
ARMS = {
    "adaptive",
    "paired",
    "whole",
    "greedy",
    "consensus",
    "additive",
    "evolve",
    "random",
    "base",
    "relative",
}


def write(file, value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    for term in (b"/Users/", b"/private/", b"/home/", b"API_KEY", b"@localhost", b'"tail":'):
        require(term not in payload, "unredacted local detail")
    with file.open("xb") as out:
        out.write(gzip.compress(payload, mtime=0))
    require(read_gz(file) == value, "round trip")


def read_gz(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def pack_public(root):
    data = {}
    for c in TASKS:
        folder = root / c / "public"
        identity = read(folder / "identity.json")
        result = read(folder / "sealed.json")
        require(identity["pool"] == read(root / c / "pool.json"), "pool")
        for k, x in result["measurements"].items():
            raw = read(folder / (k + ".json"))
            require(x == {n: v for n, v in raw.items() if n != "tail"}, "altered record")
        data[c] = {"identity": identity, "public": result}
    return data


def validate_public(data):
    require(set(data) == TASKS.keys(), "incomplete study")
    summary = {}
    for case, pair in data.items():
        pin, r = pair["identity"], pair["public"]
        require(sha(pin) == r["identity"] and pin["task"] == TASKS[case], "input pin")
        require(pin["base"] == r["base"] and (pin["seed"], pin["budget"]) == (378, 8), "settings")
        pool = pin["pool"]
        require(len(pool) == 30, "wrong roster")
        ids = list(dict.fromkeys(v["tree"] for _, v in sorted(pool.items()) if "tree" in v))
        require(
            r["inputs"] == ids and list(dict.fromkeys([r["base"], *ids])) == [r["base"], *ids],
            "input mismatch",
        )
        observations = r["measurements"]
        names = r["names"]
        target = (1 << len(names)) - 1
        require(set(r["methods"]) == ARMS, "missing methods")
        used = set()
        for k, row in observations.items():
            require(
                k == row["tree"] and row["elapsed"] >= row["seconds"] >= 0 and row["cpu"] >= 0,
                "invalid charge",
            )
            if row["bits"] is None:
                require(bool(row.get("error")), "unexplained missing verdict")
                continue
            require(
                set(row["checks"]) == set(names)
                and all(type(v) is bool for v in row["checks"].values()),
                "partial test",
            )
            require(
                row["bits"] == sum(1 << i for i, n in enumerate(names) if row["checks"][n]),
                "public bits",
            )
        require(observations[r["base"]]["bits"] not in (None, target), "negative control")
        initial = [r["base"], *ids]
        selected = next((k for k in ids if observations[k]["bits"] == target), None)
        for arm, decision in r["methods"].items():
            trace = decision["trace"]
            used.update(trace)
            require(
                trace[: len(initial)] == initial and len(set(trace)) == len(trace),
                "changed search inputs",
            )
            requests = len(trace) - len(initial)
            require(requests == len(decision["plan"]) <= 8 and decision["planning"] >= 0, "budget")
            wins = [k for k in trace if observations[k]["bits"] == target]
            winner = decision["winner"]
            require((winner in wins if wins else winner is None), "nomination")
            if selected:
                require(
                    winner == selected and requests == 0 and decision["status"] == "selected",
                    "input priority",
                )
            if winner and winner not in ids:
                require(decision["status"] == "recovered", "mislabelled recovery")
            if arm in ("base", "relative"):
                for origin in decision["plan"]:
                    a, b = origin["ends"]
                    pivot = origin["ancestor"]
                    require(
                        len({a, b, pivot}) == 3 and {a, b, pivot} <= set(initial),
                        "unsupported origin",
                    )
                    require(arm == "relative" or pivot == r["base"], "wrong ablation")
        require(used == observations.keys(), "unaccounted execution")
        summary[case] = {
            "eligible": sum("tree" in x for x in pool.values()),
            "inputs": len(ids),
            "queries": len(used),
            "unavailable": sum(x["bits"] is None for x in observations.values()),
            "winners": {k: v["winner"][:8] for k, v in r["methods"].items() if v["winner"]},
        }
    return summary


def pack_grades(root):
    data = {}
    for c in TASKS:
        records = {}
        for path in sorted((root / "gates" / c).glob("*.json")):
            raw = read(path)
            records[path.stem] = {k: v for k, v in raw.items() if k != "tail"}
        data[c] = records
    return data


def verify_grade(row, plan):
    require(
        row["seconds"] >= 0 and row["elapsed"] >= row["seconds"] and row["cpu"] >= 0, "grade charge"
    )
    if row.get("error"):
        return None
    labels = row["labels"]
    require(
        len(labels) == len(plan["names"]) and set(labels.values()) == set(plan["names"]),
        "test set drift",
    )
    passed = row["passed"]
    skipped = set(row["skipped"])
    require(set(passed) == labels.keys() - skipped and skipped <= labels.keys(), "incomplete grade")
    require(all(type(v) is bool for v in passed.values()), "invalid outcome")
    require(set(row["failed"]) == {k for k, v in passed.items() if not v}, "hidden failures")
    if set(plan["targets"]) & {labels[k] for k in skipped}:
        return None
    return bool(passed) and not row["failed"]


def verify(data, grades):
    validate_public(data)
    require(grades.keys() == TASKS.keys(), "missing grades")
    totals = {k: Counter() for k in ARMS}
    cases = {}
    for c, item in data.items():
        r = item["public"]
        g = grades[c]
        plan = PLANS[c]
        require(g["identity"]["plan"] == plan and g["identity"]["task"] == TASKS[c], "gate pin")
        require(g["identity"]["pool"] == sha(item["identity"]["pool"]), "input provenance")
        require(g["summary"]["seal"] == sha(r), "changed decision")
        base = g["negative"]
        require(verify_grade(base, plan) is False and base["tree"] == r["base"], "invalid base")
        require(
            set(plan["targets"]) & {base["labels"][k] for k in base["failed"]}, "no target failure"
        )
        require(verify_grade(g["positive"], plan) is True, "upstream gate")
        public_control = g["public-reference"]
        require(
            g["positive"]["tree"] == public_control["tree"]
            and set(public_control["checks"]) == set(r["names"])
            and all(public_control["checks"].values()),
            "upstream public",
        )
        answers = {d["winner"] for d in r["methods"].values() if d["winner"]}
        inputs = set(r["inputs"])
        evidence = {k: verify_grade(g[k], plan) for k in inputs | answers}
        require(evidence == g["summary"]["graded"], "gate decisions")
        repeats = {}
        for k, passed in evidence.items():
            require(
                k == g[k]["tree"] and g[k]["patch"] == r["measurements"][k]["patch"],
                "different program",
            )
            if k in answers and passed:
                row = g["repeat-" + k]
                require(
                    row["tree"] == k and row["patch"] == g[k]["patch"], "repeated different program"
                )
                repeats[k] = verify_grade(row, plan)
        outcomes = {}
        for label, choice in r["methods"].items():
            winner = choice["winner"]
            calls = [r["measurements"][k] for k in choice["trace"]]
            gate = [base, *[g[k] for k in sorted(inputs)]]
            if winner and winner not in inputs:
                gate.append(g[winner])
            if winner in repeats:
                gate.append(g["repeat-" + winner])
            if not winner:
                status = "uncertain" if any(t["bits"] is None for t in calls) else "miss"
            elif evidence[winner] is False or repeats.get(winner) is False:
                status = "rejected"
            elif not repeats.get(winner) or any(evidence[k] is None for k in inputs):
                status = "uncertain"
            elif winner in inputs:
                status = "selection"
            elif any(evidence[k] for k in inputs):
                status = "other_repair"
            else:
                status = "new"
            outcomes[label] = status
            totals[label].update(
                {
                    status: 1,
                    "proposals": len(calls) - len(inputs) - 1,
                    "public": len(calls),
                    "gate": len(gate),
                    "planning": choice["planning"],
                    "search_s": sum(t["elapsed"] for t in calls) + choice["planning"],
                    "gate_s": sum(t["elapsed"] for t in gate),
                    "child_cpu": sum(t["cpu"] for t in calls + gate),
                    "unknown": sum(t["bits"] is None for t in calls),
                }
            )
        cases[c] = {
            "outcomes": outcomes,
            "input_passes": sum(evidence[k] is True for k in inputs),
            "unavailable": sum(evidence[k] is None for k in inputs),
            "repeats": repeats,
        }
    return {"cases": cases, "totals": dict(sorted(totals.items()))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--public", action="store_true")
    p.add_argument("--results", type=Path, default=RESULTS)
    args = p.parse_args()
    public = args.results / "fresh-search.json.gz"
    gates = args.results / "fresh-grades.json.gz"
    if args.public:
        data = pack_public(args.pack) if args.pack else read_gz(public)
        result = validate_public(data)
        if args.pack:
            write(public, data)
    else:
        data = read_gz(public)
        rows = pack_grades(args.pack) if args.pack else read_gz(gates)
        result = verify(data, rows)
        if args.pack:
            write(gates, rows)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
