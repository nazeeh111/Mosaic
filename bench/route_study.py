"""Paired offline model routing. See ROUTING.md for the frozen protocol."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import statistics
import time
from collections import Counter
from pathlib import Path

from mosaic.routing import Router
from mosaic.workspace import digest

from .sources import DATA, LOCK, source

PIN = Path(__file__).with_name("routing.json")
LOSSES = (2.0, 0.5, 10.0)
ARMS = ("cheap", "best", "escalate", "fixed", "family", "dynamic")


def split(key):
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % 5


def dataset(raw=False):
    lock = json.loads(PIN.read_text())
    root = f"https://raw.githubusercontent.com/SWE-bench/experiments/{lock['revision']}/evaluation/verified"
    matrix = {}
    issues = None
    checks = {}
    for name, r in lock["models"].items():
        payload = source(
            f"{root}/{name}/per_instance_details.json",
            r["data"],
            DATA / "modern" / (name + ".json"),
        )
        text = source(
            f"{root}/{name}/metadata.yaml", r["meta"], DATA / "modern" / (name + ".yaml")
        ).decode()
        records = json.loads(payload)
        if issues is not None and set(records) != issues:
            raise ValueError("different issue coverage")
        issues = set(records)
        label = name.split("_", 2)[-1]
        if label in matrix:
            raise ValueError("duplicate short name")
        matrix[label] = records
        expected = re.search(r"^  resolved: (.+)$", text, re.MULTILINE)
        actual = 100 * sum(row["resolved"] for row in records.values()) / len(issues)
        checks[label] = {
            "aggregate": float(expected[1]) if expected else None,
            "instance_percent": actual,
            "dollars": sum(r["cost"] for r in records.values()),
            "calls": sum(r["api_calls"] for r in records.values()),
        }

    if not raw:
        for label, check in checks.items():
            if (
                check["aggregate"] is None
                or abs(check["aggregate"] - check["instance_percent"]) > 0.05
            ):
                del matrix[label]
    inspected = {d["id"] for d in json.loads(LOCK.read_text())["tasks"].values()}
    inspected.update(f"astropy__astropy-{n}" for n in (12907, 13033, 13236))
    rows = []
    excluded = {}
    for issue in sorted(issues):
        outs = {}
        reasons = []
        if issue in inspected:
            reasons.append("previously_inspected")
        for label, col in matrix.items():
            item = col[issue]
            if (
                not math.isfinite(item.get("cost", 0))
                or item["cost"] <= 0
                or type(item.get("resolved")) is not bool
                or not item.get("api_calls")
            ):
                reasons.append(label)
            outs[label] = {
                "usd": item["cost"],
                "passed": item["resolved"],
                "calls": item["api_calls"],
            }
        if reasons:
            excluded[issue] = reasons
        else:
            rows.append({"task": issue, "family": issue.rsplit("-", 1)[0], "outcomes": outs})
    return rows, checks, excluded


def observe(case, sequence):
    calls = 0
    usd = 0
    tried = []
    for model in sequence:
        tried.append(model)
        item = case["outcomes"][model]
        calls += item["calls"]
        usd += item["usd"]
        if item["passed"]:
            return {"solved": True, "usd": usd, "calls": calls, "attempts": tried}
    return {"solved": False, "usd": usd, "calls": calls, "attempts": tried}


def evaluate_fold(train, test, loss):
    router = Router(train)
    names = sorted(train[0]["outcomes"])
    top = sorted(names, key=lambda n: -sum(r["outcomes"][n]["passed"] for r in train))
    first = min(names, key=lambda n: sum(r["outcomes"][n]["usd"] for r in train))
    escalate = [first] + [a for a in top if a != first][:2]

    def recommend(failed, family=None, horizon=2):
        return router.advise(names, failed=failed, family=family, loss_usd=loss, horizon=horizon)

    static = recommend({first: None})["order"]
    plans = {}
    results = []
    elapsed = []
    for case in test:
        if case["task"] in router.tasks:
            raise ValueError("test contamination")
        simple = observe(case, [first])
        res = {
            "cheap": simple,
            "best": observe(case, top[:1]),
            "escalate": observe(case, escalate),
            "fixed": observe(case, [first, *static]),
        }
        group = case["family"]
        if group not in plans:
            plans[group] = recommend({first: None}, group)["order"]
        res["family"] = observe(case, [first, *plans[group]])
        failed = {}
        sequence = [first]
        step = simple
        while not step["solved"] and len(sequence) < 3:
            last = sequence[-1]
            # Read no unchosen test fields. All candidate estimates use
            # training-fold prices. Only a reached failure reveals cost.
            failed[last] = case["outcomes"][last]["usd"]
            began = time.perf_counter()
            action = recommend(failed, group, 3 - len(sequence))["next"]
            elapsed.append(time.perf_counter() - began)
            if not action:
                break
            sequence.append(action)
            step = observe(case, sequence)
        res["dynamic"] = step
        results.append(
            {
                "issue": case["task"],
                "oracle": any(r["passed"] for r in case["outcomes"].values()),
                "fold": split(case["task"]),
                "methods": res,
            }
        )
    return results, elapsed, {"cheapest": first, "highest": top[0], "fixed": [first, *static]}


def summarize(rows, loss):
    summary = {}
    for method in ARMS:
        data = [r["methods"][method] for r in rows]
        n = len(data)
        solved = sum(r["solved"] for r in data)
        cost = sum(r["usd"] for r in data)
        spent = sum(r["usd"] for r in data if not r["solved"])
        attempts = sum(len(r["attempts"]) for r in data)
        summary[method] = {
            "solved": solved,
            "misses": n - solved,
            "cost": cost,
            "on_misses": spent,
            "per_success": cost / solved if solved else None,
            "attempts": attempts,
            "unsuccessful_attempts": attempts - solved,
            "api_calls": sum(r["calls"] for r in data),
            "loss_per_issue": (cost + (n - solved) * loss) / n,
        }
    return summary


def difference(rows, loss):
    deltas = []
    outcomes = Counter()
    for row in rows:
        m = row["methods"]
        a, b = m["dynamic"], m["fixed"]
        deltas.append(a["usd"] - b["usd"] + loss * (b["solved"] - a["solved"]))
        outcomes[int(a["solved"]) - int(b["solved"])] += 1
    rng = random.Random(31337)
    bs = sorted(sum(rng.choices(deltas, k=len(rows))) / len(rows) for _ in range(5000))
    return {
        "wins": outcomes[1],
        "losses": outcomes[-1],
        "ties": outcomes[0],
        "mean": statistics.mean(deltas),
        "interval": [bs[125], bs[4874]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--raw", action="store_true", help="include the inconsistent column for audit"
    )
    args = parser.parse_args()
    rows, checks, excluded = dataset(args.raw)
    print("Retained", len(rows), "issues. Excluded", len(excluded), flush=True)
    print(
        "Inconsistent metadata",
        [n for n, d in checks.items() if d["aggregate"] != d["instance_percent"]],
    )
    result = {
        "manifest": digest(PIN.read_bytes()),
        "checks": checks,
        "excluded": excluded,
        "cases": len(rows),
        "models": sorted(rows[0]["outcomes"]),
        "plans": {},
    }
    for loss in LOSSES:
        recorded = []
        timing = []
        folds = []
        for i in range(5):
            train = [r for r in rows if split(r["task"]) != i]
            test = [r for r in rows if split(r["task"]) == i]
            outcomes, times, plan = evaluate_fold(train, test, loss)
            recorded.extend(outcomes)
            timing.extend(times)
            folds.append(plan)
            print(loss, "fold", i, "done", flush=True)
        stats = summarize(recorded, loss)
        delta = difference(recorded, loss)
        result["plans"][str(loss)] = {
            "folds": folds,
            "stats": stats,
            "delta": delta,
            "oracle": sum(r["oracle"] for r in recorded),
            "latency_s": {
                "n": len(timing),
                "median": statistics.median(timing),
                "p95": sorted(timing)[int(0.95 * len(timing))],
            },
            "outcomes": recorded,
        }
        print(
            loss,
            [(k, s["solved"], round(s["cost"], 2)) for k, s in stats.items()],
            delta,
            flush=True,
        )
        (DATA / ("routing-results.json" if args.raw else "routing-clean.json")).write_text(
            json.dumps(result, sort_keys=True) + "\n"
        )


if __name__ == "__main__":
    main()
