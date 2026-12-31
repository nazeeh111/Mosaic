"""Check the aggregate-test experiment from compressed records without source or search."""

from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict
from functools import reduce
from operator import or_
from pathlib import Path

from .evidence import require, sha
from .verify_fresh import RESULTS, read_gz

PUBLIC = RESULTS / "records-search.json.gz"
GRADE = RESULTS / "records-grade.json.gz"
FROZEN = "5dc0d0a2101f047ffd10055b6e8a8312d6635544d121beaddb89e451c9f5c676"
VERIFIED = "5c221a2b54a4df535e5316a39ef957ba5b2a14aae16ce6c43ce59cf73dd9331e"
SITES = {
    "calendar": 5,
    "statistics": 10,
    "colorsys": 10,
    "heapq": 4,
    "difflib": 5,
    "fractions": 5,
    "ntpath": 9,
    "pydoc": 4,
    "pprint": 6,
    "enum": 4,
}
METHODS = (
    "record",
    "binary",
    "pass",
    "tips",
    "whole",
    "greedy",
    "evolve",
    "paired",
    "adaptive",
    "distance",
)
ALL = (1 << 48) - 1


def charge(row):
    require(
        set(row) == {"wall", "cpu"}
        and all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in row.values()),
        "invalid timing",
    )
    return Counter(row)


def scope(trial, n):
    runs = trial["runs"]
    require(len(runs) == 4 and all(len(r) == min(n, 5) + 1 for r in runs), "worker schedule")
    observed = list(dict.fromkeys([0, *[m for row in runs for m in row]]))
    require(all(type(m) is int and 0 <= m < 1 << n for m in observed), "input range")
    available = reduce(or_, observed)
    require(available & (available + 1) == 0, "unused coordinate")
    tips = list(dict.fromkeys([0, *[r[-1] for r in runs]]))
    active = reduce(or_, tips)
    tip_bits = [1 << i for i in range(n) if active & (1 << i)]
    paths = {}
    keys = {}
    armed = trial["arms"]
    programs = trial["programs"]
    require(set(armed) == set(METHODS), "wrong methods")
    for name in METHODS:
        arm = armed[name]
        charge(arm["cost"])
        start = tips if name == "tips" else observed
        path = []
        for i, (m, key, decision) in enumerate(arm["chain"]):
            bound = 1 << len(tip_bits) if name == "tips" else available + 1
            require(
                type(m) is int and 0 <= m < bound and key in programs, "outside recorded choices"
            )
            if name == "tips":
                m = sum(b for j, b in enumerate(tip_bits) if m & (1 << j))
            require(keys.setdefault(m, key) == key, "program identity changed")
            if i < len(start):
                require(m == start[i] and decision is None, "changed input")
            else:
                require(type(decision) is str and decision, "missing decision")
            path.append((m, key))
        require(
            len(start) <= len(path) <= len(start) + 8 and len(set(path)) == len(path),
            "query budget",
        )
        hit = [j for j, (_, k) in enumerate(path) if programs[k] == ALL]
        initial = bool(hit and hit[0] < len(start))
        if hit:
            require(
                len(path) == (len(start) if initial else hit[0] + 1)
                and arm["chosen"] == path[hit[0]][1],
                "winner",
            )
            require(arm["status"] == ("selected" if initial else "recovered"), "status")
        else:
            require(
                arm["status"] in ("budget", "exhausted", "no_proposal")
                and arm["chosen"] in dict(path).values(),
                "missing witness",
            )
        paths[name] = (path, len(start))
    require(
        set(keys.values()) == programs.keys()
        and len(keys) == len(programs)
        and keys[0] == trial["source"],
        "unaccounted measurement",
    )
    require(
        all(type(v) is int and 0 <= v <= ALL for v in programs.values())
        and programs[keys[0]] != ALL,
        "public verdict",
    )
    return paths


def confirmed(trial, grade):
    nominations = {a["chosen"] for a in trial["arms"].values()}
    checks = grade["checks"]
    require(
        checks.keys() == trial["programs"].keys() and len(grade["original"]) == 64,
        "grade population",
    )
    passed = set()
    for key, evidence in checks.items():
        charge(evidence["cost"])
        rows = evidence["checks"]
        require(len(rows) == 1 + int(key in nominations) and rows[0] == rows[-1], "confirmation")
        value, ok = rows[0]
        require(
            type(value) is int
            and trial["programs"][key] == value
            and type(ok) is bool
            and (not ok or value == ALL),
            "independent result",
        )
        if ok:
            passed.add(key)
    return passed


def recount(public, grade=None):
    roster = {f"{name}-{seed}" for name in SITES for seed in range(412101, 412113)}
    require(public["search"] is None and len(public["code"]) == 64, "public stage")
    if grade is not None:
        require(grade["code"] == public["code"] and grade["search"] == sha(public), "search seal")
    shared = Counter()
    for stage in (public, grade):
        if stage is None:
            continue
        require(
            set(stage["rows"]) == roster
            and {m: v["sites"] for m, v in stage["modules"].items()} == SITES,
            "roster",
        )
        for item in stage["modules"].values():
            shared.update(charge(item["cost"]))
    costs = defaultdict(Counter)
    results = defaultdict(Counter)
    packages = defaultdict(Counter, {n: Counter() for n in SITES})
    votes = defaultdict(set)
    sources = set()
    total = Counter()
    arms = Counter()
    for key in sorted(roster):
        name = key.split("-")[0]
        trial = public["rows"][key]
        paths = scope(trial, SITES[name])
        shared.update(charge(trial["setup"]))
        gate = grade["rows"][key] if grade is not None else None
        passed = confirmed(trial, gate) if gate else set()
        if gate:
            shared.update(charge(gate["setup"]))
        base, length = paths["record"]
        initial = {k for _, k in base[:length]}
        eligible = all(trial["programs"][k] != ALL for k in initial)
        total.update(
            draws=1,
            eligible=int(eligible),
            input_pass=int(not eligible),
            graded_inputs=len(initial) - 1,
        )
        if eligible:
            packages[name]["eligible"] += 1
            total["failed_inputs"] += len(initial) - 1
        elif gate:
            total["input_rejected"] += int(not passed.intersection(initial))
        first = trial["source"] not in sources
        for method, (path, n) in paths.items():
            arm = trial["arms"][method]
            costs[method].update(charge(arm["cost"]))
            costs[method]["tests"] += len(path)
            if gate:
                for _, program in path:
                    costs[method].update(charge(gate["checks"][program]["cost"]))
            if not eligible:
                continue
            chosen = arm["chosen"]
            win = arm["status"] == "recovered"
            ok = win and (not gate or chosen in passed)
            if method == "record":
                arms.update(a for _, _, a in arm["chain"][n:])
            stats = results[method]
            stats.update(
                proposals=len(path) - n,
                public=int(win),
                rejected=int(win and not ok),
                missed=int(not ok),
            )
            stats[arm["status"]] += 1
            if ok:
                require(chosen not in initial, "submitted answer")
                selected = path[-1][0]
                multi = all(selected & ~reduce(or_, r) for r in trial["runs"])
                stats.update(
                    wins=1,
                    exact=int(bool(gate and chosen == gate["original"])),
                    multi=int(multi),
                    first=int(len(path) == n + 1),
                    distinct=int(first),
                )
                votes[method].add(key)
                packages[name][method] += 1
        if eligible:
            sources.add(trial["source"])
    total["distinct"] = len(sources)
    for method in METHODS:
        costs[method].update(shared)
        results[method].update(
            gains=len(votes["record"] - votes[method]), losses=len(votes[method] - votes["record"])
        )
    return {
        "totals": total,
        "arms": arms,
        "results": dict(results),
        "costs": dict(costs),
        "packages": dict(packages),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--search-only", action="store_true")
    args = p.parse_args()
    public = read_gz(args.public)
    grade = None if args.search_only else read_gz(args.grade)
    if args.public == PUBLIC:
        require(sha(public) == FROZEN, "published search changed")
    if grade is not None and args.grade == GRADE:
        require(sha(grade) == VERIFIED, "published grade changed")
    print("Public" if grade is None else "Verified", sha(public), sha(grade) if grade else "")
    summary = recount(public, grade)
    print(summary["totals"], summary["arms"])
    for method in METHODS:
        print(method, dict(summary["results"][method]), dict(summary["costs"][method]))
    for name, row in summary["packages"].items():
        print(name, dict(row))


if __name__ == "__main__":
    main()
