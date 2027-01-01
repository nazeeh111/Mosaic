"""Independent set-based recount. Requires neither the planner nor executable samples."""

from __future__ import annotations

import argparse
import itertools
import re
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import ROOT, require, sha
from .verify_collective import DATA, LABELS, cost, groups, inspect, load, natural

RESULTS = ROOT / "results"
ARCHIVES = [RESULTS / f"collective-{phase}-public.json.gz" for phase in ("development", "transfer")]
INPUTS = RESULTS / "lattice-inputs.json.gz"
PUBLIC = RESULTS / "lattice-search.json.gz"
GRADE = RESULTS / "lattice-grade.json.gz"
PINS = {
    INPUTS: "8f7688f3dc4a89c644f11614a5b0f4f56c4d0f43866eb418cbb70d982dd889e5",
    PUBLIC: "fdab2a4f0398065ba6e1b309fb506f1b4a1aa6d72cce68938a538472ff612a1d",
    GRADE: "f6b934319d35b82a83ab1f7580a900e9a34861e4bcf77df1395450379348d6e5",
}


def validate(raw, row, expected):
    cost(raw["time"])
    shape = raw["shape"]
    columns = raw["columns"]
    require(set(columns) == set(map(str, expected)), "column roster")
    if shape is None:
        require(all(v is None for v in columns.values()), "unknown shape")
        return {}
    name, widths = shape
    require(
        name in ("list", "tuple", "int", "str", "bool", "float")
        and len(widths) == row["width"]
        and all(natural(x) and (name in ("list", "tuple") or x == 1) for x in widths)
        and 0 < sum(widths) <= 2048,
        "shape",
    )
    usable = {}
    for key, pair in columns.items():
        if pair is None:
            continue
        number = int(key)
        ge, gt = pair
        require(
            natural(ge) and natural(gt) and ge < 1 << sum(widths) and not gt & ~ge, "signed mask"
        )
        offset = score = 0
        for i, n in enumerate(widths):
            equal = ((ge ^ gt) >> offset) & ((1 << n) - 1)
            score |= (equal == (1 << n) - 1) << i
            offset += n
        require(row["values"][number] == [score, 0, False], "archived verdict")
        usable[number] = pair
    return usable


def bound(rows, lower):
    family = set(rows)
    return lower, {s for s in family if not any(t < s for t in family)}


def price(recipe):
    _, terms = recipe
    return len(frozenset.union(*terms)), sum(map(len, terms)), len(terms)


def matches(value, expected):
    if expected is None:
        require(value is None, "invented pair")
        return
    key, (kind, groups) = value
    require(re.fullmatch("[0-9a-f]{64}", key) and type(kind) is bool, "nomination")
    actual = (kind, {frozenset(g) for g in groups})
    require(
        expected == actual
        and len(actual[1]) == len(groups)
        and all(len(g) == len(set(g)) and all(natural(i) for i in g) for g in groups),
        "incorrect bound",
    )
    return key


def review(plan, ids, usable, widths):
    """Verify the pair witness or directly construct extremal implicants."""
    if len(ids) < 2:
        require(plan == "unsupported", "abstention")
        return "unsupported"
    tests = [i for i, n in enumerate(widths) for _ in range(n)]
    a = [frozenset(k for k in ids if usable[k][0] >> i & 1) for i in range(len(tests))]
    b = [frozenset(k for k in ids if not (usable[k][1] >> i & 1)) for i in range(len(tests))]
    if isinstance(plan, list):
        i, j = plan
        require(
            natural(i) and natural(j) and max(i, j) < len(tests) and not a[i] & b[j],
            "invalid obstruction",
        )
        if i == j:
            return "position"
        require(all(x & y for x, y in zip(a, b, strict=True)), "shorter conflict")
        if tests[i] == tests[j]:
            return "same_example"
        for start, length in enumerate(widths):
            if length <= 1:
                continue
            cells = [k for k, t in enumerate(tests) if t == start]
            require(all(a[x] & b[y] for x in cells for y in cells), "single-example conflict")
        return "two_examples"
    require(
        isinstance(plan, dict) and set(plan) == {"primary", "lower", "upper", "pair"}, "decision"
    )
    require(all(x & y for x, y in itertools.product(set(a), set(b))), "unsupported solution")
    low, high = bound(a, True), bound(b, False)
    matches(plan["lower"], low)
    matches(plan["upper"], high)
    require(plan["primary"] == ("lower" if price(low) <= price(high) else "upper"), "wrong tie")
    simple = None
    for pair in map(frozenset, itertools.combinations(ids, 2)):
        if all(pair <= x for x in a) and all(pair & y for y in b):
            simple = (True, {pair})
            break
        if all(pair & x for x in a) and all(pair <= y for y in b):
            simple = (False, {pair})
            break
    matches(plan["pair"], simple)
    return "fit"


def verify_grade(gate, programs, donors, row):
    cost(gate["time"])
    hidden = gate["hidden"]
    width = row["width"]
    require(natural(hidden) and 24 <= hidden <= 128, "grade width")
    labels = gate["labels"]
    require(set(labels) == programs | set(map(str, donors)), "judged programs")
    if not programs:
        require(not gate["answers"], "unneeded grades")
        return
    require(len(gate["answers"]) == 2, "repeat count")
    answers, again = gate["answers"]
    require(answers == again and programs == answers.keys(), "judgments")
    for key, values in labels.items():
        require(
            len(values) == width + hidden
            and all(type(v) is int and -1 <= v <= len(labels) for v in values),
            "agreement labels",
        )
        score = sum((v == 0) << i for i, v in enumerate(values))
        if key in programs:
            require(
                natural(answers[key]) and answers[key] == score and (score + 1) % (1 << width) == 0,
                "independent grade",
            )
        else:
            require(score & ((1 << width) - 1) == row["values"][int(key)][0], "worker replay")


def recount(inputs, public=None, grade=None):
    require(
        inputs["archive"] == DATA and inputs["public"] == [sha(p.read_bytes()) for p in ARCHIVES],
        "corpus",
    )
    if public:
        require(
            public["pin"]["inputs"] == sha(inputs) and public["pin"]["public"] is None,
            "input identity",
        )
    if grade:
        require(grade["pin"] == {**public["pin"], "public": sha(public)}, "grade identity")
    names = set()
    seen = defaultdict(set)
    stats = defaultdict(Counter)
    totals = Counter()
    for src in ARCHIVES:
        archive = load(src)
        phase = archive["panel"]["phase"]
        prior = load(src.with_name(src.name.replace("-public.", "-grade."))) if grade else None
        if prior:
            require(prior["public"] == sha(src.read_bytes()), "prior identity")
        for index, row in enumerate(archive["cases"]):
            n = str(row["id"])
            require(n not in names, "duplicate problem")
            names.add(n)
            obs = inputs["rows"][n]
            teams = archive["panel"]["teams"].values()
            groups(row, teams)
            usable = validate(obs, row, dict(row["inputs"]))
            totals.update(tasks=1, inputs=len(row["inputs"]), ordered=len(usable))
            if not public:
                continue
            trial = public["rows"][n]
            cost(trial["time"])
            cost(trial["planning"])
            gate = grade["rows"][n] if grade else None
            if prior:
                historical, _, _, accepted = inspect(row, teams, prior["cases"][index])
                require(gate["hidden"] == prior["cases"][index]["hidden"], "test split")
            programs = set()
            donors = set()
            target = (1 << row["width"]) - 1
            for i, (pool, plan) in enumerate(zip(row["pools"], trial["plans"], strict=True)):
                label = phase + "-" + LABELS[min(2, max(0, i - 3))]
                counter = stats[label]
                if isinstance(row["plans"]["compose"][i], str):
                    expected = (
                        "passing"
                        if any(row["values"][k][0] == target for k in [row["base"], *pool])
                        else "insufficient"
                    )
                    require(plan == expected, "eligibility")
                    continue
                counter["eligible"] += 1
                ids = [k for k in pool if k in usable and k != row["base"]]
                verdict = review(plan, ids, usable, obs["shape"][1] if obs["shape"] else [])
                counter[verdict] += 1
                if verdict != "fit":
                    continue
                donors.update(ids)
                programs.update(plan[k][0] for k in ("lower", "upper", "pair") if plan[k])
                counter["pair"] += int(bool(plan["pair"]))
                if not gate:
                    continue
                results = gate["answers"][0]
                target_grade = (1 << (row["width"] + gate["hidden"])) - 1
                success = results[plan[plan["primary"]][0]] == target_grade
                counter["accepted"] += int(success)
                counter["pair_accepted"] += int(
                    bool(plan["pair"]) and results[plan["pair"][0]] == target_grade
                )
                if success:
                    seen[label].add(n)
                    others = {
                        m
                        for m, a in historical[i].items()
                        if a[1] in accepted and row["values"][a[1]][0] == target
                    }
                    counter["new_over_all"] += int(not others)
                    counter["shared_compose"] += int("compose" in others)
                    counter["shared_adaptive"] += int("adaptive" in others)
                labels = gate["labels"]
                for j in range(row["width"], row["width"] + gate["hidden"]):
                    if any(labels[str(d)][j] < 0 for d in ids):
                        counter["unavailable"] += 1
                        continue
                    a, b = (labels[plan[k][0]][j] for k in ("lower", "upper"))
                    require(a >= 0 and b >= 0, "conforming endpoints")
                    counter["disagree" if a != b else "correct" if a == 0 else "wrong"] += 1
            require(
                programs == trial["measured"].keys()
                and all(v == [target, 0, False] for v in trial["measured"].values()),
                "public executions",
            )
            totals.update(programs=len(programs))
            if gate:
                verify_grade(gate, programs, donors, row)
    for result in (inputs, public, grade):
        if result:
            require(result["rows"].keys() == names and len(names) == 68, "population")
            cost(result["setup"])
            cost(result["time"])
    for label, row in stats.items():
        row["tasks"] = len(seen[label])
    return totals, dict(stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=INPUTS)
    parser.add_argument("--public", type=Path, default=PUBLIC)
    parser.add_argument("--grade", type=Path, default=GRADE)
    parser.add_argument("--public-only", action="store_true")
    args = parser.parse_args()
    data = []
    for path in [args.inputs, args.public] + ([] if args.public_only else [args.grade]):
        obj = load(path)
        if path in PINS:
            require(sha(obj) == PINS[path], "changed published file")
        print(path.name, sha(obj), obj["time"])
        data.append(obj)
    totals, results = recount(*data)
    print(dict(totals))
    for k, v in results.items():
        print(k, dict(v))


if __name__ == "__main__":
    main()
