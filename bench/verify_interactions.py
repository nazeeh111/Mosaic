"""Independently re-score each trial, including failed searches. No planner imports."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_fresh import RESULTS, read_gz
from .verify_separation import timing

SEARCH = RESULTS / "interactions-search.json.gz"
GRADE = RESULTS / "interactions-grade.json.gz"
COHORTS = {
    "local": [398001, 12],
    "pairs": [399001, 12],
    "triples": [400001, 12],
    "missing": [401001, 4],
}
ARMS = {
    "rescue",
    "earlier",
    "adaptive",
    "whole",
    "evolve",
    "paired",
    "pairs-only",
    "no-sharing",
    "random-rows",
    "mapped",
}
MODULES = set(read(ROOT / "kernels.json")) | set(read(ROOT / "learned_order_inputs.json"))
CHOICES = "5657b9f3301b8fcf34c6e1addd640381c1574341aad53b1f2441a1f814398166"
HELD = "b9d37d272839823ea06cebccf26b5cd5d77635779be568ea17d7ae9fa520e8f7"


def all_passed(results, n, length):
    require(
        len(results) == n and all(type(v) is int and 0 <= v < 1 << length for v in results),
        "invalid bit vector",
    )
    return all(x == (1 << length) - 1 for x in results)


def public_trial(cohort, row):
    n = 12 if cohort == "local" else 18
    width = {"local": 1, "pairs": 2, "triples": 3, "missing": 3}[cohort]
    edits = {"local": 24, "missing": 17}.get(cohort, 18)
    require(
        len(row["inputs"]) == len(set(row["inputs"])) == 3
        and len(row["functions"]) == len(set(row["functions"])) == n
        and set(row["functions"]) <= MODULES
        and set(row["arms"]) == ARMS,
        "trial roster",
    )
    groups = row["groups"]
    require(
        sorted(x for g in groups for x in g) == list(range(n))
        and all(len(g) == width for g in groups),
        "test partition",
    )
    programs = row["programs"]
    passing = set()
    for key, r in programs.items():
        checks = r["checks"]
        if all_passed(checks, n, 48):
            passing.add(key)
        score = sum(
            1 << j for j, g in enumerate(groups) if all(checks[i] == (1 << 48) - 1 for i in g)
        )
        require(len(key) == 64 and type(r["score"]) is int and score == r["score"], "public grade")
    require(all(programs[k]["score"] == 0 for k in row["inputs"]), "positive initial feedback")
    seen = {}
    winners = set()
    for arm in row["arms"].values():
        timing(arm["cost"])
        chain = arm["chain"]
        path = [k for _, k, _ in chain]
        require(
            path[:3] == row["inputs"] and 3 <= len(path) == len(set(path)) <= 27,
            "budget or starting state",
        )
        left, right = chain[1][0], chain[2][0]
        require(
            not left & right and (left | right) == (1 << edits) - 1 and chain[0][0] == 0,
            "edit vocabulary",
        )
        for index, (m, k, label) in enumerate(chain):
            require(
                type(m) is int
                and 0 <= m < 1 << edits
                and seen.setdefault(m, k) == k
                and k in programs,
                "program changed",
            )
            require((label is None) == (index < 3), "role")
        hits = passing.intersection(path)
        if hits:
            require(
                hits == {path[-1]} and arm["winner"] == path[-1] and arm["status"] == "recovered",
                "wrong nomination",
            )
            winners.update(hits)
        else:
            require(
                arm["winner"] is None and arm["status"] in ("budget", "no_proposal", "exhausted"),
                "wrong abstention",
            )
    require(
        len(seen) == len(programs) and set(seen.values()) == programs.keys(), "unaccounted programs"
    )
    timing(row["setup"])
    return winners


def grade_trial(row, winners, grade):
    results = grade["results"]
    require(results.keys() == set(row["inputs"]) | winners, "missing independent verdict")
    n = len(row["functions"])
    passed = set()
    for k, value in results.items():
        timing(value["cost"])
        tests = value["tests"]
        require(len(tests) == 2 and tests[0] == tests[1], "unconfirmed comparison")
        if all_passed(tests[0], n, 64):
            passed.add(k)
    timing(grade["setup"])
    original = grade["original"]
    require(len(original) == 64 and original not in row["inputs"], "original was an input")
    return passed, passed & {original} if not passed.intersection(row["inputs"]) else set()


def recount(public, grade=None):
    require(
        public["public"] is None
        and public["pin"]["cohorts"] == COHORTS
        and set(public["pin"]["arms"]) == ARMS
        and public["pin"]["budget"] == 24,
        "settings",
    )
    require(
        public["rows"].keys()
        == {
            f"{c}-{s}" for c, (first, count) in COHORTS.items() for s in range(first, first + count)
        },
        "trial coverage",
    )
    timing(public["setup"])
    if grade is not None:
        require(
            grade["pin"] == public["pin"]
            and grade["public"] == sha(public)
            and grade["rows"].keys() == public["rows"].keys(),
            "search changed",
        )
        timing(grade["setup"])
    totals = {c: defaultdict(Counter) for c in COHORTS}
    for key, row in public["rows"].items():
        cohort = key.split("-")[0]
        winners = public_trial(cohort, row)
        passed = accepted = set()
        if grade is not None:
            g = grade["rows"][key]
            passed, accepted = grade_trial(row, winners, g)
        for name, a in row["arms"].items():
            proposal = a["winner"]
            n = len(a["chain"]) - 3
            stats = totals[cohort][name]
            stats.update(timing(a["cost"]))
            stats.update(
                trials=1,
                proposals=n,
                programs=n + 3,
                nominated=int(bool(proposal)),
                no_answer=int(not proposal),
                accepted=int(proposal in accepted),
                independent=int(proposal in passed),
                passing_inputs=len(passed.intersection(row["inputs"])),
            )
            for budget in (8, 12, 16, 20, 24):
                stats[f"at_{budget}"] += int(proposal in accepted and n <= budget)
    return totals


def totals(public, grade):
    """Reprice a run of each policy with its own setup and verification."""
    results = recount(public, grade)
    preparation = timing(public["setup"]) + timing(grade["setup"])
    for stage in (public, grade):
        for row in stage["rows"].values():
            preparation.update(timing(row["setup"]))
    overall = {}
    for name in sorted(ARMS):
        arm = sum((data[name] for data in results.values()), Counter())
        price = preparation.copy()
        for key, row in public["rows"].items():
            candidate = row["arms"][name]["winner"]
            for tree in row["inputs"] + ([candidate] if candidate else []):
                price.update(timing(grade["rows"][key]["results"][tree]["cost"]))
        arm["total_seconds"] = arm["seconds"] + price["seconds"]
        arm["total_cpu"] = arm["cpu"] + price["cpu"]
        overall[name] = arm
    return {**results, "overall": overall}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=SEARCH)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--search-only", action="store_true")
    a = p.parse_args()
    public = read_gz(a.public)
    grade = None if a.search_only else read_gz(a.grade)
    if a.public == SEARCH:
        require(sha(public) == CHOICES, "public record digest")
    if grade is not None and a.grade == GRADE:
        require(sha(grade) == HELD, "grade digest")
    results = recount(public) if grade is None else totals(public, grade)
    print(json.dumps(results, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
