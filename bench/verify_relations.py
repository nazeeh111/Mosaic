"""Recount the sealed selection, independent observations and charged executions offline."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .rebuild_relations import CANDIDATES, SEARCH
from .relations import fit
from .verify_alignment import duration
from .verify_fresh import RESULTS, read_gz, write
from .verify_promotion import GRADE, PUBLIC, count_panel

SEAL = "786a7330690f8d6c5ba7dd1b246a2bbce04fa85bddd688c747490905b04f8e08"
KEYS = "70f5876f7998cfed9b7f03349e959ba47b74b6cbd701150533db9d17a8ce7c14"
TESTS = "18e9c6db3ade22c44c1883cdfe75dd2fbbe5f0576686f15e25279fc7f3e76719"
GRADES = RESULTS / "relation-grades.json.gz"
CONTROLS = ["base", "reference", "prior", "prior_single", "greedy"]
STAGES = ("upstream", "panel", "extra", "file")


def cost(row):
    require(all(duration(row[k]) for k in ("seconds", "cpu")), "invalid timing")
    return Counter(seconds=row["seconds"], cpu=row["cpu"])


def public(data):
    require(
        data["seal"] == SEAL == sha({k: v for k, v in data.items() if k != "seal"}),
        "changed selection",
    )
    plan = data["plan"]
    require(
        plan["past"] == read_gz(PUBLIC)["seal"]
        and plan["training"] == sha(GRADE.read_bytes())
        and sha(fit()) == sha(plan["proof"]),
        "training record mismatch",
    )
    require(
        all(sha((ROOT / (name + ".py")).read_bytes()) == h for name, h in plan["drivers"].items()),
        "development code changed",
    )
    results = data["results"]
    names = set(plan["names"])
    require(
        results.keys() == plan["trees"].keys() == set(CONTROLS + CANDIDATES) and len(names) == 13,
        "changed programs or tasks",
    )
    counts = {}
    for name, r in results.items():
        require(
            r["tree"] == plan["trees"][name]
            and r["exit"] == 0
            and r["checks"].keys() == names
            and all(type(x) is bool for x in r["checks"].values())
            and all(not r["checks"][k] for k in r["errors"]),
            "invalid development run",
        )
        counts[name] = sum(r["checks"].values())
    winners = [n for n in CANDIDATES if counts[n] == len(names)]
    require(
        winners == data["passes"] == CANDIDATES[:5] and data["selected"] == winners[0],
        "selection order",
    )
    return counts


def extra(record):
    """Reclassify raw answers with an independent check of the direction of each relation."""
    a = record["answers"]
    require(sha(a) == record["digest"] and a["schema"] == 1, "observer changed")
    labels = {}
    totals = defaultdict(Counter)
    for row in a["probes"]:
        group, case, api = (row[k] for k in ("section", "case", "api"))
        expected = row["expected"]
        key = (group, case, api)
        require(
            key not in labels and (type(expected) is bool or expected is None), "invalid question"
        )
        labels[key] = expected
        if "error" in row:
            require("observed" not in row and row["error"], "ambiguous exception")
            status = "exception"
        else:
            x = row["observed"]
            require(x is None or type(x) is bool, "unexpected observation")
            status = "unknown" if x is None else "correct" if x is expected else "wrong"
        require(row["status"] == status, "classification error")
        totals[group][status] += 1
    require(len(labels) == 682 and sha(sorted(labels.items())) == KEYS, "question or label drift")
    for (group, case, api), expected in labels.items():
        if group in {"controls", "intersection", "rewrite", "underdetermined"}:
            continue
        item, direction = case.split("/")
        if item.startswith("mask_"):
            mask = int(item.split("_")[1])
            contained, contains = (mask & 15) == 15, mask < 16
        elif item in {"missing"}:
            contained, contains = False, True
        elif item in {"wider", "extra_arity", "scalar"}:
            contained, contains = True, False
        elif item in {"shift", "axis_order", "arity", "flattened_unary", "disjoint", "nested_flat"}:
            contained, contains = False, False
        else:
            contained, contains = True, True
        if direction == "reverse":
            contained, contains = contains, contained
        decision = {
            "is_subset": contained,
            "le": contained,
            "is_superset": contains,
            "ge": contains,
            "is_proper_subset": contained and not contains,
            "lt": contained and not contains,
            "is_proper_superset": contains and not contained,
            "gt": contains and not contained,
            "Eq": contained and contains,
            "Eq.simplify": contained and contains,
        }
        require(expected is decision[api], "wrong reference relation")
    require(
        dict(totals).keys() == a["counts"].keys()
        and all(counter == Counter(a["counts"][group]) for group, counter in totals.items()),
        "incorrect totals",
    )
    return sum(totals.values(), Counter())


def recount(stage, row):
    require(
        row.get("exit", 0) == 0 and not row.get("error") and cost(row) <= cost(row["charge"]),
        "incomplete execution",
    )
    if stage == "upstream":
        require(
            row["executed"] == 5
            and row["skipped"] == 0
            and row["passed"] is (not row["failed"] and not row["errors"]),
            "invalid upstream tests",
        )
        return row["failed"], row["errors"]
    if stage == "panel":
        return count_panel(row)
    if stage == "extra":
        return extra(row)
    tests = row["answers"]
    require(
        len(tests) == 100 and sha(sorted(tests)) == TESTS and sha(tests) == row["digest"],
        "different upstream file",
    )
    return dict(Counter(tests.values()))


def verify(data, grades):
    scores = public(data)
    pin = grades["pin"]
    require(
        pin["public"] == SEAL
        and pin["python"] == read_gz(PUBLIC)["identity"]["python"]
        and pin["drivers"]["fixtures/relation_panel.py.in"] == data["plan"]["held"]
        and all(sha((ROOT / f).read_bytes()) == h for f, h in pin["drivers"].items()),
        "different measurement inputs",
    )
    trials = grades["trials"]
    require(grades["setup"].keys() == set(STAGES), "missing setup charges")
    used = set()
    tables = defaultdict(dict)
    charges = {k: cost(grades["setup"][k]) for k in STAGES}
    for name in CONTROLS + data["passes"]:
        for stage in STAGES:
            for index in range(1, 2 if name in CONTROLS else 3):
                key = f"{stage}-{name}-{index}"
                used.add(key)
                row = trials[key]
                require(
                    all(row[field] == data["results"][name][field] for field in ("tree", "patch")),
                    "different program",
                )
                charges[stage] += cost(row["charge"])
                measure = recount(stage, row)
                if index == 1:
                    tables[name][stage] = measure
                else:
                    prior = trials[f"{stage}-{name}-1"]
                    require(
                        measure == tables[name][stage]
                        and row.get("answers") == prior.get("answers"),
                        "different repeat",
                    )
    require(used == trials.keys(), "unaccounted observations")
    require(
        tables["reference"]["upstream"] == ([], [])
        and tables["base"]["upstream"] == (["test_Eq", "test_issue_19378"], []),
        "failed calibration",
    )
    total = cost(data["prepared"]) + cost(data["setup"])
    charges["development"] = total + sum(
        (cost(r["charge"]) for r in data["results"].values()), Counter()
    )
    charges["selected_trial"] = cost(data["plan"]["planning"]) + cost(
        data["results"][data["selected"]]["charge"]
    )
    return scores, tables, charges


def pack(root):
    raw = {f.stem: read(f) for f in root.glob("*.json")}
    pin = raw.pop("pin")
    setup = {stage: raw.pop("setup-" + stage) for stage in STAGES}
    for row in raw.values():
        row.pop("tail", None)
    return {"pin": pin, "setup": setup, "trials": raw}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--file", type=Path, default=GRADES)
    a = p.parse_args()
    data = read_gz(SEARCH)
    grades = pack(a.pack) if a.pack else read_gz(a.file)
    scores, tables, charges = verify(data, grades)
    if a.pack:
        write(a.file, grades)
    print("development", scores)
    for name, row in tables.items():
        print(
            name,
            "five tests",
            row["upstream"],
            "exposed",
            row["panel"],
            "extra",
            dict(row["extra"]),
            "file",
            row["file"],
        )
    print(json.dumps(charges, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
