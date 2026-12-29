"""Recompute the comparisons from file identities, 48 public answers and 64 reserved answers."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_alignment import duration
from .verify_fresh import RESULTS, read_gz

PUBLIC = RESULTS / "isolation-search.json.gz"
GRADE = RESULTS / "isolation-checks.json.gz"
LIVE = RESULTS / "isolation-live.json.gz"
REVERSE = RESULTS / "isolation-reverse.json.gz"
ARMS = {"select", "adaptive", "paired", "greedy", "whole", "random", "additive", "join", "file"}
NAMES = list(read(ROOT / "kernels.json"))
TRIALS = [f"{n}-{s}" for n in (3, 6, 12) for s in range(290001, 290013)]
TARGET = (1 << 48) - 1
HELD = (1 << 64) - 1


def cost(row):
    require(duration(row["seconds"]) and duration(row["cpu"]), "invalid timing")
    return Counter(seconds=row["seconds"], cpu=row["cpu"])


def verify_row(row, grade=None):
    names = row["modules"]
    answers = row["answers"]
    inputs = row["inputs"]
    positive = (1 << (len(names) + 1)) - 1
    require(
        row["decisions"].keys() == ARMS and row["cache"].keys() == set(names),
        "missing policy or component",
    )
    require(
        {i for i, _ in row["visits"]} == set(range(4))
        and inputs == list(dict.fromkeys([row["base"], *(k for _, k in row["visits"])])),
        "different inputs",
    )
    require(
        len({tuple(r["files"]) for r in answers.values()}) == len(answers), "duplicate programs"
    )
    for key, answer in answers.items():
        columns = answer["files"]
        flags = 0
        joint = True
        for i, (name, h) in enumerate(zip(names, columns, strict=True)):
            value = row["cache"][name][h]["mask"]
            require(
                len(h) == 64 and type(value) is int and 0 <= value <= TARGET, "bad public example"
            )
            if value == TARGET:
                flags |= 1 << i
            joint &= bool(value & 1)
        require(
            len(key) == 64 and (flags | (int(joint) << len(names))) == answer["bits"],
            "wrong public verdict",
        )

    def files(keys, i):
        return {answers[key]["files"][i] for key in keys}

    for i, name in enumerate(names):
        require(files(answers, i) == row["cache"][name].keys(), "unaccounted execution")
    selected = next((k for k in inputs if answers[k]["bits"] == positive), None)
    require(selected != inputs[0], "base already passes")
    needed = set(inputs)
    all_measured = set(inputs)
    for arm, step in row["decisions"].items():
        cost(step["planning"])
        proposal = step["proposed"]
        require(
            not (proposal and (proposal in inputs or selected or arm == "select")), "illegal query"
        )
        if proposal:
            all_measured.add(proposal)
        expected = selected or (
            proposal if proposal and answers[proposal]["bits"] == positive else None
        )
        require(step["winner"] == expected, "incorrect winner")
        if expected:
            needed.add(expected)
    require(all_measured == answers.keys(), "unaccounted program")
    first = [
        next((answers[k]["files"][i] for k in inputs if answers[k]["bits"] & (1 << i)), None)
        for i in range(len(names))
    ]
    if not selected:
        copied = row["decisions"]["file"]["winner"]
        require(
            (answers[copied]["files"] if copied else None) == (first if all(first) else None),
            "different file baseline",
        )
    if grade:
        require(grade["cache"].keys() == set(names), "missing reserved component")
        for i, n in enumerate(names):
            require(grade["cache"][n].keys() == files(needed, i), "reserved inputs changed")
            for r in grade["cache"][n].values():
                require(
                    type(r["mask"]) is int and 0 <= r["mask"] <= HELD, "invalid reserved answers"
                )

    def accepts(k):
        return bool(
            grade
            and k
            and answers[k]["bits"] == positive
            and all(
                grade["cache"][name][h]["mask"] == HELD
                for name, h in zip(names, answers[k]["files"], strict=True)
            )
        )

    def charge(keys):
        c = Counter()
        for i, n in enumerate(names):
            for value in files(keys, i):
                c.update(cost(row["cache"][n][value]))
                c["modules"] += 1
        return c

    bill = cost(row["generation"]) + cost(row["measurement"])
    stats = {}
    for arm, step in row["decisions"].items():
        bill += cost(step["planning"])
        key = step["winner"]
        price = charge(set(inputs) | ({step["proposed"]} if step["proposed"] else set()))
        stats[arm] = (
            price
            + cost(step["planning"])
            + Counter(
                submitted=step["proposed"] is not None,
                public=key is not None,
                accepted=accepts(key),
                novel=accepts(key) and not selected,
                eligible_public=bool(key and not selected),
                join_step=step["arm"] == "join",
                missed=not key,
                same_as_file=bool(
                    key and not selected and key == row["decisions"]["file"]["winner"]
                ),
            )
        )
    require(cost(row["total"]) >= bill, "incomplete physical timing")
    return Counter(
        tasks=1,
        workers=4,
        visits=len(row["visits"]),
        inputs=len(inputs) - 1,
        selected=bool(selected),
        incomplete=not all(first),
        eligible=not selected,
    ), stats


def verify(public, grades=None):
    require(public["rows"].keys() == set(TRIALS), "missing opportunity")
    if grades:
        require(
            grades["seal"] == sha(public) and grades["rows"].keys() == set(TRIALS),
            "different searches",
        )
    totals = {}
    arms = {}
    elapsed = cost(public["setup"])
    extra = cost(grades["setup"]) if grades else Counter()
    for label in TRIALS:
        n, seed = map(int, label.split("-"))
        row = public["rows"][label]
        require(row["seed"] == seed and row["modules"] == NAMES[:n], "wrong task")
        grade = grades["rows"][label] if grades else None
        totals_for_row, stats = verify_row(row, grade)
        elapsed.update(cost(row["total"]))
        if grade:
            extra.update(cost(grade["charge"]))
        for size in (n, "all"):
            totals.setdefault(size, Counter()).update(totals_for_row)
            group = arms.setdefault(size, {n: Counter() for n in sorted(ARMS)})
            for arm, x in stats.items():
                group[arm].update(x)
    return {"totals": totals, "methods": arms, "search_cost": elapsed, "reserved_cost": extra}


def check_live(public, live, grades):
    expected = public["rows"]["12-290001"]
    arms = live["results"]
    require(
        arms.keys() == {"shared", "cold", "batch", "ordered"}
        and live["pin"]["roster"] == expected["visits"]
        and live["pin"]["base"] == expected["base"],
        "changed live observations",
    )
    require(
        arms["cold"]["trace"] == arms["shared"]["trace"]
        and arms["cold"]["tree"] == arms["shared"]["tree"],
        "different shared decision",
    )
    mapping = [[*NAMES, "joint"].index(name) for name in sorted([*NAMES, "joint"])]
    full = (1 << len(mapping)) - 1
    configs = live["pin"]["configs"]
    require(
        configs["shared"] == configs["cold"]
        and configs["shared"]["isolate"] == {n: [n + ".py"] for n in NAMES}
        and configs["shared"]["defer"] == ["joint"],
        "different scoped tasks",
    )
    totals = {}
    for name, r in arms.items():
        trace = r["trace"]
        last = {}
        commands = 0
        require(
            name == r["arm"]
            and len(r["confirmations"]) == 2
            and [q["tree"] for q in trace if q["role"] in ("input", "base")] == expected["inputs"]
            and sum(q["role"] == "search" for q in trace) <= 1,
            "live trial order",
        )
        for row in trace:
            k = row["tree"]
            missing = row["unknown"]
            known = full ^ missing
            require(
                not row["cached"]
                and row["passed"] is not None
                and 0 <= missing <= full
                and not row["passed"] & missing,
                "invalid trial",
            )
            if k in expected["answers"]:
                measured = expected["answers"][k]["bits"]
                reindexed = sum((measured >> i & 1) << j for j, i in enumerate(mapping))
                require(reindexed & known == row["passed"], "live and in-memory checks differ")
            if k in last:
                before = last[k]
                require(
                    row["role"] == "resolve"
                    and before["unknown"] & missing == missing
                    and row["passed"] & ~before["unknown"] == before["passed"],
                    "changed resolution",
                )
                commands += (before["unknown"] ^ missing).bit_count()
            else:
                commands += 1 if name == "batch" else known.bit_count()
            last[k] = row
        winner = last[r["tree"]]
        require(
            not winner["unknown"]
            and r["confirmations"] == [winner["passed"]] * 2
            and (winner["passed"] == full) == r["solution"],
            "confirmation drift",
        )
        if name == "shared":
            versions = set()
            hits = 0
            for row in trace:
                key = row["tree"]
                require(
                    key in expected["answers"] and row["role"] in {"base", "input", "search"},
                    "missing live projection",
                )
                for j, i in enumerate(mapping):
                    if i == len(NAMES) or row["unknown"] & (1 << j):
                        continue
                    pair = i, expected["answers"][key]["files"][i]
                    hits += int(pair in versions)
                    versions.add(pair)
            require(hits == r["shared"], "incorrect per-file reuse")
        commands += 2 * (1 if name == "batch" else len(mapping))
        require(
            commands == r["processes"] + r["shared"] and (name == "shared" or r["shared"] == 0),
            "process accounting",
        )
        if r["solution"]:
            require(r["tree"] in expected["answers"] and grades, "ungraded solution")
            values = expected["answers"][r["tree"]]["files"]
            labels = grades["rows"]["12-290001"]["cache"]
            held = sum(labels[n][h]["mask"].bit_count() for n, h in zip(NAMES, values, strict=True))
        else:
            held = None
        totals[name] = {
            "status": r["status"],
            "held": held,
            "processes": r["processes"],
            "shared": r["shared"],
            "search": r["search"],
            "load_search_audit": cost(r["load"]) + cost(r["search"]) + cost(r["audit"]),
        }
    return totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=PUBLIC)
    args = p.parse_args()
    public = read_gz(args.public)
    grades = read_gz(GRADE) if GRADE.exists() else None
    data = verify(public, grades)
    if LIVE.exists():
        first = read_gz(LIVE)
        data["live"] = check_live(public, first, grades)
        if REVERSE.exists():
            second = read_gz(REVERSE)
            data["reverse"] = check_live(public, second, grades)
            for arm, row in first["results"].items():
                repeated = second["results"][arm]
                require(
                    repeated.keys() == row.keys()
                    and all(
                        repeated[k] == v
                        for k, v in row.items()
                        if k not in ("audit", "load", "report", "search")
                    ),
                    "different decision or execution in reverse order",
                )
            for name in ("live", "reverse"):
                results = data[name]
                data[name + "_ratio"] = {
                    k: results["cold"]["load_search_audit"][k]
                    / results["shared"]["load_search_audit"][k]
                    for k in ("seconds", "cpu")
                }
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
