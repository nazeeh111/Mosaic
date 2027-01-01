"""Reconstruct each conditional choice without Mosaic or worker source."""

from __future__ import annotations

import argparse
import itertools
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import require, sha
from .verify_collective import DATA, accounting, cost, load, natural
from .verify_lattice import ARCHIVES, RESULTS
from .verify_lattice_tail import GRADE as OLD_GRADE
from .verify_lattice_tail import PINS, PUBLIC, screened

SEARCH = RESULTS / "switch-search.json.gz"
GRADE = RESULTS / "switch-grade.json.gz"
METHODS = ("double", "single", "basic", "one", "constant", "originals")
COSTS = [
    "none empty neg pos one singleton equals less",
    "even pairs size shorter fits exact inside",
    "ends alpha digits upper lower space trimmed any all",
    "repeated reverse",
    "ascending descending",
]
WEIGHT = {k: w for w, names in enumerate(COSTS, 1) for k in names.split()}
SMALL = {"none", "empty", "neg", "pos", "one", "singleton", "even", "pairs"}


def partitions(columns, width, basic=False):
    """Use ordinary sets of example indices in place of bit operations."""
    all_ = frozenset(range(width))
    excluded = {all_, frozenset()}
    atoms = {}
    for i, (key, bits) in enumerate(columns):
        require(key[0] in WEIGHT and natural(bits) and bits < 2**width, "guard mask")
        if basic and key[0] not in SMALL:
            continue
        pos = frozenset(j for j in all_ if bits >> j & 1)
        if pos not in excluded:
            atoms[i] = pos
            excluded.update([pos, all_ - pos])
            yield ((i, True),), pos, all_ - pos
    if basic:
        return

    def cost(pair):
        return sum(WEIGHT[columns[j][0][0]] for j in pair)

    for i, j in sorted(itertools.combinations(atoms, 2), key=cost):
        for left, right in ((True, True), (True, False), (False, True), (False, False)):
            pos = (atoms[i] if left else all_ - atoms[i]) & (atoms[j] if right else all_ - atoms[j])
            if pos not in excluded:
                excluded.update([pos, all_ - pos])
                yield ((i, left), (j, right)), pos, all_ - pos


def actions(row, plan):
    """Rebuild the worker intersections once per partition, before restricting to a group."""
    width = row["width"]
    quality = {int(i): q for i, q in plan["quality"].items()}
    defaults = {int(i): v for i, v in plan["simple"].items()}
    require(
        set(defaults) == {i for i in quality if i < 0} and 11 <= len(defaults) <= 13,
        "fallback inputs",
    )
    require(set(defaults) == set(range(-len(defaults), 0)), "fallback roster")
    by_test = [set() for _ in range(width)]
    for i, (miss, errors, size, identity) in quality.items():
        if i < 0:
            result = defaults[i]
            require(result[1:] == [0, False], "simple provider")
        else:
            result = row["values"][i]
            require(row["keys"][i] == identity, "source identity")
        passed = result[0]
        require(
            natural(size)
            and size
            and re.fullmatch("[a-f0-9]{64}", identity)
            and miss == width - passed.bit_count()
            and errors == result[1].bit_count()
            and 0 <= passed < 2**width - 1,
            "candidate quality or passing provider",
        )
        for j in range(width):
            if passed >> j & 1:
                by_test[j].add(i)

    def routes(basic):
        for terms, yes, no in partitions(plan["columns"], width, basic):
            price = sum(WEIGHT[plan["columns"][i][0][0]] for i, _ in terms)
            yield (
                terms,
                price,
                set.intersection(*(by_test[j] for j in yes)),
                set.intersection(*(by_test[j] for j in no)),
            )

    options = list(routes(False))
    small = list(routes(True))
    ordinary = set(quality) - defaults.keys()
    for index, pool in screened(row):
        workers = ordinary.intersection(pool)
        original = workers.intersection(row["pools"][index])
        for method in METHODS:
            available = (
                original
                if method == "originals"
                else set(defaults)
                if method == "constant"
                else workers
            )
            pairs = (
                [(available, set(defaults)), (set(defaults), available)]
                if method == "one"
                else [(available, available)]
            )
            result = None
            for terms, price, can_left, can_right in small if method == "basic" else options:
                if method == "single" and len(terms) > 1:
                    continue
                for yes, no in pairs:
                    left = min(yes & can_left, key=quality.get, default=None)
                    right = min(no & can_right, key=quality.get, default=None)
                    if left is None or right is None:
                        continue
                    require(left != right, "passing single worker")
                    u, v = quality[left], quality[right]
                    order = (
                        len(terms),
                        price,
                        tuple(u[d] + v[d] for d in range(3)),
                        terms,
                        u[3],
                        v[3],
                    )
                    if result is None or order < result[0]:
                        result = order, [[list(t) for t in terms], left, right]
            yield str(index), method, result and result[1]


def validate(row, item, grading=None):
    p = item["plan"]
    width = row["width"]
    short = (1 << width) - 1
    require(cost(item["planning"]) <= cost(item["time"]), "planning time")
    require(set(p["choices"]) == {str(i) for i, _ in screened(row)}, "pool roster")
    require(all(set(q) == set(METHODS) for q in p["choices"].values()), "methods")
    prepared = set()
    for k, method, recipe in actions(row, p):
        choice = p["choices"][k][method]
        if recipe is None:
            require(choice is None, "unjustified program")
            continue
        require(choice and len(choice) == 4 and choice[:3] == recipe, "different choice")
        h = choice[-1]
        require(
            re.fullmatch("[0-9a-f]{64}", h) and item["public"][h] == [short, 0, False], "public fit"
        )
        prepared.add(h)
    require(prepared == item["public"].keys(), "unreported execution")
    if grading is None:
        return {}
    cost(grading["time"])
    require(natural(grading["reserved"]) and 24 <= grading["reserved"] <= 128, "reserved count")
    runs = grading["runs"]
    require(len(runs) == 2 * bool(prepared), "two repeats")
    if not prepared:
        return {}
    require(runs[0] == runs[1] and prepared == runs[0].keys(), "grade disagreement")
    full = (1 << (width + grading["reserved"])) - 1
    require(
        all(natural(v) and v <= full and v & short == short for v in runs[0].values()),
        "different public verdict",
    )
    return {k: v == full for k, v in runs[0].items()}


def verify(public, grade=None):
    require(
        public["pin"]["roster"] == DATA
        and public["pin"]["sources"] == [sha(f.read_bytes()) for f in ARCHIVES],
        "source pins",
    )
    if grade:
        require(
            grade["search"] == sha(public)
            and grade["pin"] == public["pin"]
            and grade["runtime"] == public["runtime"],
            "public seal",
        )
    old, old_grade = load(PUBLIC), load(OLD_GRADE)
    require(
        sha(old) == PINS[PUBLIC] and sha(old_grade) == PINS[OLD_GRADE],
        "previous comparison",
    )
    for report in [public, grade]:
        if report is not None:
            require(report["rows"].keys() == old["rows"].keys(), "cohort")
            accounting(
                report["total"], [report["setup"], *(r["time"] for r in report["rows"].values())]
            )
    methods = defaultdict(Counter)
    solved = defaultdict(set)
    distinct = defaultdict(set)
    by_task = defaultdict(Counter)
    counts = Counter()
    timing = Counter()
    for f in ARCHIVES:
        archive = load(f)
        require(archive["panel"]["runtime"] == public["runtime"], "runtime")
        for r in archive["cases"]:
            n = str(r["id"])
            if n not in public["rows"]:
                require(not dict(screened(r)), "missing case")
                continue
            item = public["rows"][n]
            old_p = old["rows"][n]
            old_g = old_grade["rows"][n]
            p = item["plan"]
            extra = grade["rows"][n] if grade else None
            if extra:
                require(extra["reserved"] == old_g["hidden"], "extra examples")
            accepted = validate(r, item, extra)
            counts.update(tasks=1, executed=len(item["public"]), fallbacks=len(p["simple"]))
            timing.update(item["planning"])
            for j, idx in enumerate(old_p["ids"]):
                k = str(idx)
                counts["groups"] += 1
                by_task[n]["groups"] += 1
                group = (n, idx)
                previous = old_p["result"]["plans"][j]
                if grade and isinstance(previous, dict):
                    pair = previous["pair"]
                    if (
                        pair
                        and old_g["answers"][0][pair[0]]
                        == (1 << (r["width"] + old_g["hidden"])) - 1
                    ):
                        solved["pair"].add(group)
                for m, choice in p["choices"][k].items():
                    stats = methods[m]
                    if choice is None:
                        stats["no_fit"] += 1
                        continue
                    stats["proposed"] += 1
                    by_task[n]["proposed_" + m] += 1
                    if not grade:
                        continue
                    _, a, b, key = choice
                    ok = accepted[key]
                    stats["accepted" if ok else "rejected"] += 1
                    if ok:
                        by_task[n][m] += 1
                        solved[m].add(group)
                        distinct[m].add((n, key))
                        if m in ("double", "single", "basic"):
                            num = sum(i not in r["pools"][idx] for i in (a, b))
                            stats["discarded_" + str(num)] += 1
                            stats["used_exception"] += int(any(r["values"][i][1] for i in (a, b)))
    require(counts["groups"] == 955, "group count")
    for m in METHODS:
        if grade:
            methods[m]["unique"] = len(distinct[m])
            methods[m]["tasks"] = len({n for n, k in solved[m]})
    contrasts = {}
    if grade:
        for m in (*METHODS[1:], "pair"):
            contrasts[m] = [
                len(solved["double"] - solved[m]),
                len(solved[m] - solved["double"]),
                len(solved["double"] & solved[m]),
            ]
        controls = solved["one"] | solved["constant"] | solved["pair"]
        counts["additional"] = len(solved["double"] - controls)
        counts["other_only"] = len(controls - solved["double"])
        counts["union"] = len(solved["double"] | controls)
    return {
        "counts": counts,
        "methods": dict(methods),
        "planning": dict(timing),
        "contrasts": contrasts,
        "by_task": dict(by_task),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, default=SEARCH)
    parser.add_argument("--grade", type=Path, default=GRADE)
    parser.add_argument("--before-grade", action="store_true")
    args = parser.parse_args()
    public = load(args.public)
    if args.public == SEARCH:
        require(
            sha(public) == "49cdc32c8e52b0806a2d3ef4f68236a989db593c01905747a3e9897f46650de9",
            "changed public plan",
        )
    grade = None if args.before_grade else load(args.grade)
    if grade is not None and args.grade == GRADE:
        require(
            sha(grade) == "3f055a448bd2a5326e4ead9598d7b8c6984fe235d3dec55ee3d744cba307ba09",
            "grade seal",
        )
    result = verify(public, grade)
    print(json.dumps(result, sort_keys=True, indent=2))
