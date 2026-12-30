"""Check the recorded choices, test splits, unsuccessful searches and cost curves offline."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .evidence import require, sha
from .verify_fresh import RESULTS, read_gz, write
from .verify_separation import timing, trial

BUDGETS = (4, 8, 16, 24, 32, 48)
ARMS = ("copy", "scoped", "indexed", "adaptive", "paired", "v1", "undivided", "automatic")
SEEDS = {"development": 381001, "fresh": 384001}
PUBLIC = RESULTS / "locating-search.json.gz"
GRADE = RESULTS / "locating-grade.json.gz"
GRADE_SEAL = "8c0f32baf75208c1e3d397889a72c1a247e6ae4e42ac9329c99ad3dfbb2f1921"
SEAL = "d8895c9c1f8b693b203434c0fd1ef86c506fb8a7beb78652a32d6715239fd369"


def compatible(before, program, alternatives, positives):
    """Rebuild plausible single-file explanations without the planner or an edit graph."""
    n = len(program["files"])
    for bit in (1 << i for i in range(n + 1)):
        if len({p["score"] & bit for p in before}) < 2:
            continue
        keep = count = 0
        for i, h in enumerate(program["files"]):
            yes, no = set(), set()
            for p in before:
                (yes if p["score"] & bit else no).add(p["files"][i])
            if yes & no:
                continue
            if h not in yes | no:
                break
            count += 1
            keep += int(h in yes)
        else:
            if (count, keep) == (alternatives, positives):
                return True
    return False


def splits(row, arm):
    rec = row["arms"][arm]
    steps = rec["splits"]
    order = [i for i, _, _ in steps]
    require(order == sorted(set(order)) and (not steps or arm == "automatic"), "split order")
    keys = row["inputs"] + rec["trials"]
    for i, n, k in steps:
        require(
            all(type(x) is int for x in (i, n, k))
            and 1 <= i <= len(rec["trials"])
            and 2 <= n <= len(row["modules"])
            and 0 <= k <= n,
            "split bounds",
        )
        index = len(row["inputs"]) + i - 1
        require(
            compatible(
                [row["programs"][t] for t in keys[:index]],
                row["programs"][keys[index]],
                n,
                k,
            ),
            "no check supports split",
        )
    return len(steps)


def validate(public, *, sealed=True):
    require(not sealed or sha(public) == SEAL, "different public record")
    plan = public["pin"]["plan"]
    require(
        plan["seeds"] == SEEDS
        and plan["arms"] == list(ARMS)
        and plan["budget"] == 48
        and plan["public"] is None,
        "wrong search plan",
    )
    require(
        public["rows"].keys()
        == {f"{name}-{seed}" for name, start in SEEDS.items() for seed in range(start, start + 12)},
        "wrong roster",
    )
    for key, row in public["rows"].items():
        require(row["seed"] == int(key.split("-")[1]) and row["depth"] == 2, "different task")
        require(not row["selected"] and row["arms"].keys() == set(ARMS), "ineligible pool")
        for arm in ARMS:
            splits(row, arm)


def verify(public, grade, *, sealed=True):
    require(not sealed or sha(grade) == GRADE_SEAL, "different grade")
    validate(public, sealed=sealed)
    require(
        grade["pin"]["plan"] == {**public["pin"]["plan"], "public": sha(public)}
        and grade["rows"].keys() == public["rows"].keys(),
        "grade bound to another search",
    )
    result = {}
    for label, record in (("search", public), ("grade", grade)):
        bill = timing(record["pin"]["setup"])
        for row in record["rows"].values():
            bill.update(timing(row["charge"]))
        result[label] = bill
    for name in SEEDS:
        counts, generation = Counter(), Counter()
        totals = {a: Counter() for a in ARMS}
        for key, row in sorted(public["rows"].items()):
            if not key.startswith(name + "-"):
                continue
            g = grade["rows"][key]
            stats, tally = trial(row, g, expected_arms=set(ARMS), budget=48)
            counts.update(tally)
            generation.update(timing(row["generation"]))
            for arm, stat in stats.items():
                attempts = row["arms"][arm]
                winner = attempts["winner"]
                stat.update(
                    {f"at_{b}": int(stat["accepted"] and stat["queries"] <= b) for b in BUDGETS}
                )
                stat.update({"misses": 1 - stat["accepted"], "splits": len(attempts["splits"])})
                if winner:
                    for k, v in timing(g["checks"][winner]["cost"]).items():
                        stat["validation_" + k] += v
                totals[arm].update(stat)
        result[name] = {"counts": counts, "generation": generation, "arms": totals}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--pack", type=Path)
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    public = read_gz(a.public)
    if a.pack:
        records = read_gz(a.pack)
        verify(public, records)
        write(a.grade, records)
    results = verify(public, read_gz(a.grade), sealed=a.public == PUBLIC)
    if a.json:
        print(json.dumps(results, indent=2))
        return
    for name in ("search", "grade"):
        print(name, dict(results[name]))
    for name in SEEDS:
        cohort = results[name]
        print(name, dict(cohort["counts"]), dict(cohort["generation"]))
        for arm, stat in cohort["arms"].items():
            print(
                arm,
                *(stat[f"at_{b}"] for b in BUDGETS),
                *(
                    stat[k]
                    for k in (
                        "misses",
                        "rejected",
                        "queries",
                        "file_tests",
                        "splits",
                        "best_checks",
                    )
                ),
                *(
                    round(stat[k], 3)
                    for k in ("seconds", "cpu", "validation_seconds", "validation_cpu")
                ),
            )


if __name__ == "__main__":
    main()
