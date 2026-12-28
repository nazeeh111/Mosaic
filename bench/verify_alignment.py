"""Recount the four-task comparison from the complete public execution table."""

from __future__ import annotations

import argparse
import math
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_fresh import RESULTS, read_gz, write

PUBLIC = RESULTS / "alignment-public.json.gz"
TASKS = read(ROOT / "alignment-inputs.json")
METHODS = frozenset(
    [
        "select",
        "whole",
        "consensus",
        "greedy",
        "additive",
        "evolve",
        "random",
        "paired",
        "adaptive",
        "merge",
        "v4",
        "v5",
        "expanded",
        "local",
    ]
)


def pack(folder):
    all_cases = {}
    for c in TASKS:
        current = folder / c / "public"
        identity = read(current / "identity.json")
        require(read(folder / c / "pool.json") == identity["pool"], "pool replaced")
        data = read(current / "sealed.json")
        for name, decision in data["methods"].items():
            require(decision == read(current / (name + ".json")), "different nomination")
        kind = {}
        for key, event in data["observations"].items():
            raw = read(current / (key + ".json"))
            require(
                {k: v for k, v in raw.items() if k != "tail"}
                == {k: v for k, v in event.items() if k != "bits"},
                "different measurement",
            )
            require(
                sha((folder / c / "review" / (key + ".patch")).read_bytes()) == event["patch"],
                "patch identity",
            )
            if event["bits"] is None:
                last = raw.get("tail", "").strip().splitlines()
                label = last[-1].split(":", 1)[0] if last else ""
                kind[key] = label if label.isidentifier() and label.endswith("Error") else "other"
        all_cases[c] = {"identity": identity, "public": data, "exceptions": kind, "seal": sha(data)}
    return all_cases


def duration(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def verify(bundle):
    require(bundle.keys() == TASKS.keys(), "task set changed")
    screen = read_gz(RESULTS / "alignment-screen.json.gz")["broader"]["rows"]
    counts = Counter()
    totals = {arm: Counter() for arm in sorted(METHODS)}
    versions = set()
    for c, t in TASKS.items():
        record = bundle[c]
        identity, data = record["identity"], record["public"]
        require(sha(data) == record["seal"], "public decisions changed")
        names = data["names"]
        require(sha(identity) == data["identity"] and identity["case"] == c, "changed identity")
        versions.add(sha([identity[k] for k in ("files", "deps", "python", "tzdata")]))
        require((identity["seed"], identity["limit"]) == (378, 8), "search settings")
        require(set(identity["arms"]) == data["methods"].keys() == METHODS, "search roster")
        pool = identity["pool"]
        require(
            pool["task"] == t and t["sources"].keys() == pool["applications"].keys(),
            "wrong sources",
        )
        keys = sorted({v for v in pool["applications"].values() if v})
        require(pool["inputs"] == keys and pool["base"] not in keys, "input deduplication")
        require(
            [p["pair"] for p in pool["pairs"]]
            == [p["pair"] for p in screen[t["id"]] if p["matched"]],
            "pair set changed",
        )
        counts.update(
            {"submitted": len(t["sources"]), "applied": len(keys), "retained": pool["retained"]}
        )
        counts.update("pair_" + r["status"] for r in pool["pairs"])
        rows = data["observations"]
        require(names and sorted(set(names)) == names, "check identities")
        full = (1 << len(names)) - 1
        require(
            record["exceptions"].keys() == {k for k, r in rows.items() if r["bits"] is None},
            "exception accounting",
        )
        counts.update(record["exceptions"].values())
        for k, r in rows.items():
            require(
                r["tree"] == k
                and all(duration(r[x]) for x in ("seconds", "elapsed", "cpu", "child_cpu")),
                "charge",
            )
            require(
                r["elapsed"] >= r["seconds"] and r["child_cpu"] + 1e-5 >= r["cpu"], "undercharged"
            )
            if r["bits"] is None:
                require(r.get("error") and "checks" not in r, "missing observation")
            else:
                checks = r["checks"]
                require(
                    sorted(checks) == names
                    and all(type(v) is bool for v in checks.values())
                    and not r.get("error"),
                    "incomplete check",
                )
                require(
                    type(r["bits"]) is int
                    and r["bits"] == sum(1 << j for j, k in enumerate(names) if checks[k]),
                    "check result",
                )
        require(rows[pool["base"]]["bits"] not in (None, full), "negative control")
        counts.update({"programs": len(rows), "unknown": len(record["exceptions"])})
        inputs = [pool["base"], *keys]
        seen = set()
        for method, result in data["methods"].items():
            trace = result["trace"]
            order = [r["tree"] for r in trace]
            seen.update(order)
            extras = len(trace) - len(inputs)
            require(
                order[: len(inputs)] == inputs
                and len(set(order)) == len(order)
                and 0 <= extras <= 8,
                "query budget",
            )
            require(method != "select" or extras == 0, "selection searched")
            require(
                [r["role"] for r in trace]
                == ["base", *(["input"] * len(keys)), *(["search"] * extras)],
                "roles",
            )
            require(all(duration(result[k]) for k in ("planning", "planning_cpu")), "planning")
            hits = [k for k in order if rows[k]["bits"] == full]
            winner = hits[0] if hits else None
            require(result["winner"] == winner, "wrong nomination")
            if winner in inputs:
                require(not extras and result["status"] == "selected", "input priority")
            elif winner:
                require(
                    winner == order[-1] and result["status"] == "recovered", "continued past a hit"
                )
            else:
                require(
                    result["status"] in ("budget", "inconclusive", "no_proposal", "exhausted"),
                    "wrong miss",
                )
            unavailable = sum(rows[k]["bits"] is None for k in order)
            status = (
                "selected"
                if winner in keys
                else "new"
                if winner
                else "uncertain"
                if unavailable
                else "miss"
            )
            totals[method].update(
                {
                    status: 1,
                    "programs": len(order),
                    "extra": extras,
                    "unknown": unavailable,
                    "wall": sum(rows[k]["elapsed"] for k in order) + result["planning"],
                    "cpu": sum(rows[k]["child_cpu"] for k in order) + result["planning_cpu"],
                    "first": int(winner is not None and extras == 1),
                }
            )
        require(seen == rows.keys(), "hidden or unused observations")
    require(len(versions) == 1, "implementation or dependency drift")
    return counts, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--file", type=Path, default=PUBLIC)
    args = parser.parse_args()
    records = pack(args.pack) if args.pack else read_gz(args.file)
    counts, totals = verify(records)
    if args.pack:
        write(args.file, records)
    print("public", counts)
    print("method new selected miss uncertain first programs extra unknown cpu wall")
    for method, row in totals.items():
        print(
            method,
            *(
                row[k]
                for k in [
                    "new",
                    "selected",
                    "miss",
                    "uncertain",
                    "first",
                    "programs",
                    "extra",
                    "unknown",
                ]
            ),
            round(row["cpu"], 2),
            round(row["wall"], 2),
        )


if __name__ == "__main__":
    main()
