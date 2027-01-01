"""Recount the additional failed-search groups and all budgeted proposals offline."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import require, sha
from .verify_collective import LABELS, cost, load
from .verify_lattice import ARCHIVES, INPUTS, RESULTS, review, validate, verify_grade

PUBLIC = RESULTS / "lattice-tail-search.json.gz"
GRADE = RESULTS / "lattice-tail-grade.json.gz"
PINS = {
    PUBLIC: "5671fdf82f039b1ca4c5a00807a4a919f0b16d42647c6fdbb2cc887f7e08fcde",
    GRADE: "1868a9afa0e240c177324691813df19db75f01341c02c3299271c67021852934",
}


def screened(row):
    """Recompute the scope by looking for an original witness on each public example."""
    target = (1 << row["width"]) - 1
    for i, pool in enumerate(row["pools"]):
        options = set(pool) - {row["base"]}
        if len(options) < 2:
            continue
        if any(row["values"][k][0] == target for k in [*pool, row["base"]]):
            continue
        for plans in row["plans"].values():
            options.update(plans[i][0])
        available = [row["values"][k][0] for k in options]
        if target in available:
            continue
        if all(any(mask >> j & 1 for mask in available) for j in range(row["width"])):
            yield i, sorted(options)


def recount(raw, public, grade=None):
    require(
        public["pin"]["inputs"] == sha(raw) and public["pin"]["search"] is None, "search inputs"
    )
    sources = public["source_cost"]
    require(sources["public"] == [sha(f.read_bytes()) for f in ARCHIVES], "archives")
    if grade:
        require(
            grade["pin"] == {**public["pin"], "search": sha(public)}
            and grade["source_cost"] == sources,
            "public seal",
        )
    for clock in (sources, public, grade):
        if clock:
            cost(clock["time"])
    totals = Counter()
    allrows = set()
    stats = defaultdict(Counter)
    tasks = defaultdict(set)
    pair_first = defaultdict(set)
    distinct = set()
    for f in ARCHIVES:
        prior = load(f)
        phase = prior["panel"]["phase"]
        if grade:
            old_grade = load(f.with_name(f.name.replace("-public.", "-grade.")))
            require(old_grade["public"] == sha(f.read_bytes()), "previous grade seal")
        for row in prior["cases"]:
            key = str(row["id"])
            selected = dict(screened(row))
            if not selected:
                continue
            allrows.add(key)
            entries = public["rows"][key]
            require(entries["ids"] == list(selected), "changed cohort")
            cost(sources["cases"][key])
            obs = entries["obs"]
            trial = entries["result"]
            cost(trial["time"])
            cost(trial["planning"])
            gate = grade["rows"][key] if grade else None
            expected = set().union(*selected.values())
            totals.update(groups=len(selected), programs=len(expected))
            usable = validate(obs, row, expected)
            require(obs["shape"] == raw["rows"][key]["shape"], "shape drift")
            require(
                all(k in obs["columns"] and obs["columns"][k] is None for k in obs["rejected"]),
                "filter",
            )
            for i in set(dict(row["inputs"])).intersection(expected):
                require(
                    obs["columns"][str(i)] == raw["rows"][key]["columns"][str(i)],
                    "changed original",
                )
            nominees = set()
            donors = set()
            for (idx, pool), plan in zip(selected.items(), trial["plans"], strict=True):
                tag = phase + "-" + LABELS[min(2, max(0, idx - 3))]
                c = stats[tag]
                c["eligible"] += 1
                ids = [k for k in pool if k in usable]
                verdict = review(plan, ids, usable, obs["shape"][1] if obs["shape"] else [])
                c[verdict] += 1
                if verdict != "fit":
                    continue
                donors.update(ids)
                nominees.update(plan[k][0] for k in ("lower", "upper", "pair") if plan[k])
                c["pair"] += int(bool(plan["pair"]))
                if not gate:
                    continue
                answers = gate["answers"][0]
                full = (1 << (row["width"] + gate["hidden"])) - 1
                main = plan[plan["primary"]]
                solved = answers[main[0]] == full
                c["accepted"] += int(solved)
                c["rejected"] += int(not solved)
                c["pair_accepted"] += int(bool(plan["pair"]) and answers[plan["pair"][0]] == full)
                # Exploratory policy chosen after seeing the original two rows.
                fallback = plan["pair"] or main
                if answers[fallback[0]] == full:
                    pair_first[tag].add(key)
                    distinct.add((key, fallback[0]))
                    c["pair_first"] += 1
                    support = set().union(*fallback[1][1])
                    c["needs_trial_source"] += int(bool(support - set(row["pools"][idx])))
                if solved:
                    tasks[tag].add(key)
                    used = set().union(*main[1][1])
                    c["using_trials"] += int(bool(used - set(row["pools"][idx])))
                    originals = [k for k in row["pools"][idx] if k in usable and k != row["base"]]
                    # The old class has a fit exactly when every lower/upper pair intersects.
                    width = sum(obs["shape"][1])
                    possible = all(
                        any(
                            (usable[k][0] >> i & 1) and not (usable[k][1] >> j & 1)
                            for k in originals
                        )
                        for i in range(width)
                        for j in range(width)
                    )
                    c["impossible_before"] += int(not possible)
                for n in range(row["width"], row["width"] + gate["hidden"]):
                    if any(gate["labels"][str(d)][n] < 0 for d in ids):
                        c["unavailable"] += 1
                        continue
                    a, b = (gate["labels"][plan[k][0]][n] for k in ("lower", "upper"))
                    require(a >= 0 and b >= 0, "noncomparable endpoint")
                    c["disagree" if a != b else "correct" if a == 0 else "wrong"] += 1
            require(
                nominees == trial["measured"].keys()
                and all(
                    x == [(1 << row["width"]) - 1, 0, False] for x in trial["measured"].values()
                ),
                "public tests",
            )
            totals.update(nominations=len(nominees), usable=len(usable))
            if gate:
                previous = next(c for c in old_grade["cases"] if c["id"] == row["id"])
                require(
                    gate["hidden"] == previous["hidden"], "different number of grading examples"
                )
                verify_grade(gate, nominees, donors, row)
    require(
        set(sources["cases"]) == allrows == public["rows"].keys()
        and (not grade or grade["rows"].keys() == allrows),
        "task roster",
    )
    require(all(totals[k] == v for k, v in sources["counts"].items()), "screen totals")
    totals["pair_first_programs"] = len(distinct)
    for tag, c in stats.items():
        c["tasks"] = len(tasks[tag])
        c["pair_first_tasks"] = len(pair_first[tag])
    return totals, dict(stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--public-only", action="store_true")
    args = p.parse_args()
    inputs = [load(INPUTS)]
    for path in [args.public] + ([] if args.public_only else [args.grade]):
        obj = load(path)
        if path in PINS:
            require(sha(obj) == PINS[path], "result pin")
        print(path.name, sha(obj), obj["time"])
        inputs.append(obj)
    counts, details = recount(*inputs)
    print(dict(counts))
    for group, values in details.items():
        print(group, dict(values))
