"""Recompute trial decisions and paired costs without executing any generated code."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_alignment import duration
from .verify_fresh import RESULTS, read_gz, write

ARMS = {
    "adaptive",
    "whole",
    "paired",
    "additive",
    "copy",
    "join",
    "automatic",
    "scoped",
    "indexed",
    "dense-adaptive",
    "dense-automatic",
}
SEEDS = {"development": 378001, "transfer": 381001}
PUBLIC = RESULTS / "separation-search.json.gz"
GRADE = RESULTS / "separation-grade.json.gz"
SEAL = "214dd6352751647d3c9fbc7f27fb1ce8259dca3b50197827abaf7e631926c07f"
NAMES = set(read(ROOT / "learned_order_inputs.json"))
TARGET = (1 << 48) - 1
HELD = (1 << 64) - 1


def timing(row):
    require(all(duration(row[k]) for k in ("seconds", "cpu")), "invalid timing")
    return Counter({k: row[k] for k in ("seconds", "cpu")})


def observations(row, n):
    programs = row["programs"]
    for key, program in programs.items():
        require(len(key) == 64 and len(program["files"]) == n, "file identity")
        masks = [c[h]["mask"] for c, h in zip(row["cache"], program["files"], strict=True)]
        require(all(type(x) is int and 0 <= x <= TARGET for x in masks), "invalid observation")
        passed = sum(1 << i for i, x in enumerate(masks) if x == TARGET)
        if all(x & 1 for x in masks):
            passed |= 1 << n
        agree = sum(x << (48 * j) for j, x in enumerate(masks))
        require(program["dense"] == agree and passed == program["score"], "verdict drift")
    for i, cache in enumerate(row["cache"]):
        require({p["files"][i] for p in programs.values()} == cache.keys(), "unaccounted component")


def trial(row, grade, *, expected_arms=ARMS, budget=4):
    order, modules = row["order"], row["modules"]
    programs, inputs, arms = row["programs"], row["inputs"], row["arms"]
    n = len(modules)
    require(
        n == 9
        and set(modules) == NAMES
        and set(order) == {f"part_{i}.py" for i in range(n)}
        and len(inputs) == len(set(inputs))
        and len(row["cache"]) == n,
        "different tasks",
    )
    observations(row, n)
    target = (1 << (n + 1)) - 1
    selected = next((t for t in inputs if programs[t]["score"] == target), None)
    require(
        selected == row["selected"] and arms.keys() == (set() if selected else expected_arms),
        "missing arm or winning original",
    )
    nominations = {selected} if selected else set()
    seen = set(inputs)
    stats = {}
    for name, rec in arms.items():
        attempts = rec["trials"]
        chain = inputs + attempts
        require(
            len(attempts) <= (1 if name == "copy" else budget) and len(chain) == len(set(chain)),
            "duplicate or excess trials",
        )
        seen.update(chain)
        wins = [t for t in chain if programs[t]["score"] == target]
        require(
            wins == ([rec["winner"]] if rec["winner"] else []) and (not wins or wins == chain[-1:]),
            "false nomination",
        )
        if wins:
            nominations.update(wins)
        bill = timing(rec["planning"])
        count = 0
        for i, cache in enumerate(row["cache"]):
            for h in sorted({programs[t]["files"][i] for t in chain}):
                bill.update(timing(cache[h]))
                count += 1
        stats[name] = Counter(
            {
                "queries": len(attempts),
                "file_tests": count,
                "public": int(bool(wins)),
                "best_checks": max(programs[t]["score"].bit_count() for t in chain),
                **bill,
            }
        )
    require(seen == programs.keys(), "unaccounted program")
    if not selected:
        first = [
            next((programs[t]["files"][i] for t in inputs if programs[t]["score"] & (1 << i)), None)
            for i in range(n)
        ]
        copied = arms["copy"]["winner"]
        require(
            (programs[copied]["files"] if copied else None) == (first if all(first) else None),
            "incorrect copying baseline",
        )
    require(grade["checks"].keys() == nominations, "missing reserved grade")
    failures = set()
    for key, r in grade["checks"].items():
        timing(r["cost"])
        require(
            len(r["answers"]) == n and all(type(x) is int and 0 <= x <= HELD for x in r["answers"]),
            "invalid held result",
        )
        if any(x != HELD for x in r["answers"]):
            failures.add(key)
    for name, stat in stats.items():
        step = arms[name]
        accepted = bool(step["winner"]) and step["winner"] not in failures
        stat.update(
            {
                "accepted": int(accepted),
                "rejected": int(step["winner"] in failures),
                "first": int(accepted and len(step["trials"]) == 1),
                "second": int(accepted and len(step["trials"]) <= 2),
            }
        )
    missing = dict(grade["missing"])
    require(
        len(missing) == len(grade["missing"])
        and set(missing) <= NAMES
        and all(type(v) is bool for v in missing.values()),
        "bad diagnostic",
    )
    return stats, Counter(
        {
            "trials": 1,
            "eligible": int(not selected),
            "inputs": len(inputs),
            "nominations": len(nominations),
            "rejected": len(failures),
            "missing_original": int(bool(missing)),
            "unavailable_original": int(not all(missing.values())),
        }
    )


def verify(public, grade, *, published=True):
    require(grade["pin"]["plan"]["public"] == sha(public), "grade bound to another search")
    require(not published or sha(public) == SEAL, "different public record")
    expected = {
        f"{cohort}-{d}-{seed}"
        for cohort, first in SEEDS.items()
        for d in (1, 2)
        for seed in range(first, first + 12)
    }
    require(public["rows"].keys() == grade["rows"].keys() == expected, "different roster")
    require(public["pin"]["plan"]["files"] == grade["pin"]["plan"]["files"], "different drivers")
    summary = {}
    for stage, data in [("search", public), ("grade", grade)]:
        require(
            data["pin"]["plan"]["stage"] == stage and data["pin"]["plan"]["seeds"] == SEEDS,
            "settings",
        )
        cost = timing(data["pin"]["setup"])
        for r in data["rows"].values():
            cost.update(timing(r["charge"]))
        summary[stage] = cost
    for key, row in public["rows"].items():
        cohort, depth, seed = key.split("-")
        require(int(seed) == row["seed"] and int(depth) == row["depth"], "wrong task")
        stats, tally = trial(row, grade["rows"][key])
        group = summary.setdefault(
            cohort + "-" + depth,
            {
                "counts": Counter(),
                "arms": {k: Counter() for k in sorted(ARMS)},
                "generation": Counter(),
            },
        )
        group["counts"].update(tally)
        group["generation"].update(timing(row["generation"]))
        for arm, total in stats.items():
            group["arms"][arm].update(total)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--json", action="store_true")
    p.add_argument("--pack", type=Path)
    a = p.parse_args()
    public = read_gz(a.public)
    if a.pack:
        grades = read_gz(a.pack)
        verify(public, grades)
        write(a.grade, grades)
    totals = verify(public, read_gz(a.grade), published=a.public == PUBLIC)
    if a.json:
        print(json.dumps(totals, indent=2))
        return
    for key, group in totals.items():
        if key in ("search", "grade"):
            print(key, dict(group))
        else:
            print(key, dict(group["counts"]), dict(group["generation"]))
            for name, stat in group["arms"].items():
                print(
                    name,
                    *[
                        stat[m]
                        for m in (
                            "first",
                            "second",
                            "accepted",
                            "rejected",
                            "queries",
                            "file_tests",
                            "best_checks",
                        )
                    ],
                    round(stat["seconds"], 3),
                    round(stat["cpu"], 3),
                )


if __name__ == "__main__":
    main()
