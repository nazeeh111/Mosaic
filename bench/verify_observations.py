"""Check the unlabelled questions and recount distinctions without executing any worker."""

from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .input_screen import collect
from .verify_alignment_gate import check_cost, folder, totals
from .verify_fresh import RESULTS, read_gz, write

OUTPUT = RESULTS / "observations.json.gz"
CASE = "sympy__sympy-20438"
WIDTHS = {"raw": 6, "vary": 2, "printed": 2, "issue": 2}


def eligible(study, roster):
    ids = sorted({v["tree"] for v in roster.values() if "tree" in v})
    results = study["gates"]
    bits = {r["tree"]: r["bits"] for r in study["probes"]}
    valid = [
        k
        for k in ids
        if k != study["base"] and not results[k]["build_failure"] and bits[k] is not None
    ]

    def total(k):
        return results[k]["errors"] + results[k]["failures"]

    pairs = [
        (a, b, total(a) != total(b))
        for a, b in itertools.combinations(valid, 2)
        if bits[a] == bits[b]
        and all(results[a][key] == results[b][key] for key in ("executed", "skipped"))
    ]
    return valid, pairs, bits


def profiles(episodes):
    totals = Counter()
    selected = None
    for name in ("historical", "expansion"):
        for raw in (RESULTS / (name + ".jsonl")).read_bytes().splitlines():
            original = json.loads(raw)
            study = original.get("expanded", original)
            if (
                not study
                or "gates" not in study
                or not episodes.get(study["instance"], {}).get("review_only")
            ):
                continue
            valid, pairs, bits = eligible(study, original["pool"])
            differences = sum(d for _, _, d in pairs)
            totals.update(cases=1, valid=len(valid), pairs=len(pairs), different=differences)
            if study["instance"] == CASE:
                selected = original, valid, pairs, bits
            else:
                require(not differences, "changed case selection")
    require(
        selected and totals == {"cases": 6, "valid": 49, "pairs": 104, "different": 14},
        "profile drift",
    )
    return selected


def coverage(episodes):
    pins = {k: v for k, v in read(ROOT / "excerpt-inputs.json").items() if v["stage"] == "python"}
    require(pins.keys() == episodes.keys(), "incomplete traces")
    n = Counter()
    for name, v in episodes.items():
        rows = v["review_only"]
        ids = [o["id"] for cmd in rows for o in cmd["observations"]]
        require(
            len(rows) + sum(v["omitted_by_first_reason"].values()) == v["actions"]
            and len(set(ids)) == v["distinct_inputs"]
            and v["trace"] == pins[name]["trace"]
            and all(q["message"] < q["response"] and q["observations"] for q in rows),
            "missing action",
        )
        n.update(
            commands=len(rows),
            actions=v["actions"],
            questions=len(ids),
            distinct=len(set(ids)),
            jobs=int(bool(ids)),
        )
    require(
        n == {"actions": 1787, "commands": 35, "distinct": 42, "questions": 45, "jobs": 11}
        and episodes[CASE]["review_only"][0]["source"]
        == "12b0b6587df2deb8974f2c67c8c20d4fdabb78dc60fbc6423db10a50a4c95e18",
        "different worker question",
    )
    return profiles(episodes)


def compare(pairs, values):
    def differs(group, x, y):
        return any(values[x][k] != values[y][k] for k in group)

    counts = Counter()
    for a, b, different in pairs:
        kind = "unequal" if different else "same"
        counts[kind] += 1
        if a not in values or b not in values:
            counts["missing-" + kind] += 1
            continue
        for name in WIDTHS:
            if not differs([name], a, b):
                continue
            counts[f"{name}-{kind}"] += 1
            if not differs(["raw"], a, b):
                counts[f"{name}-after-raw-{kind}"] += 1
            if not differs(WIDTHS.keys() - {name}, a, b):
                counts[f"{name}-unique-{kind}"] += 1
    return counts


def check(d):
    check_cost(d["scan"])
    original, ids, pairs, bits = coverage(d["scan"]["episodes"])
    panel = original["expanded"]
    inputs = [panel["base"], *ids]
    setup = d["preparation"]
    require(
        len(ids) == 18
        and len(original["pool"]) == 30
        and panel["all_inputs_failed"]
        and setup["roster"] == sha(original["pool"])
        and setup["base"] == panel["base"]
        and sorted(setup["inputs"]) == ids
        and type(setup["seconds"]) in (float, int)
        and 0 <= setup["seconds"] < float("inf"),
        "different pool",
    )
    earlier = {}
    missing = {}
    charges = Counter()
    for mode in ("forward", "reverse"):
        frame = d[mode]
        pin = frame["identity"]
        require(
            pin["case"] == "20438"
            and pin["study"] == sha(original)
            and pin["programs"] == inputs
            and pin["mode"] == mode
            and frame.keys() == set(inputs) | {"identity", "setup"},
            "changed controls",
        )
        for key, digest in pin["drivers"].items():
            require(
                key
                in {"native", "fresh_search", "expansion_checks", "observe_sets", "fixtures/sets"}
                and sha((ROOT / (key + ".py")).read_bytes()) == digest,
                "different driver",
            )
        require(len(pin["drivers"]) == 5 and pin["python"].startswith("3.11."), "incomplete run")
        require(pin["python"] == d["forward"]["identity"]["python"], "different interpreter")
        charges.update(totals({"run-setup": frame["setup"], **{k: frame[k] for k in inputs}}))
        for k in inputs:
            r = frame[k]
            require(r["tree"] == k and r["patch"] == panel["gates"][k]["patch"], "program drift")
            if "error" in r:
                missing[k] = r["error"]
                continue
            values = r["values"]
            require(
                r["exit"] == 0
                and values.keys() == WIDTHS.keys()
                and all(len(values[g]) == size for g, size in WIDTHS.items())
                and all(
                    set(v) == {"exception"} or set(v) == {"type", "repr"}
                    for group in values.values()
                    for v in group
                ),
                "missing value",
            )
            if r["bits"] != bits[k]:
                missing[k] = "public disagreement"
            elif earlier.setdefault(k, values) != values:
                missing[k] = "question order"
    stable = {k: v for k, v in earlier.items() if k not in missing}
    return compare(pairs, stable), missing, charges


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--sources", type=Path)
    p.add_argument("--file", type=Path, default=OUTPUT)
    args = p.parse_args()
    if args.pack:
        if not args.sources:
            p.error("packing requires the input directory")
        data = {k: folder(args.pack / k) for k in ("forward", "reverse")}
        data["preparation"] = read(args.pack / "pool.json")
    else:
        data = read_gz(args.file)
    if args.sources:
        start, cpu = time.monotonic(), time.process_time()
        episodes = collect(args.sources)
        if args.pack:
            data["scan"] = {
                "episodes": episodes,
                "seconds": time.monotonic() - start,
                "cpu": time.process_time() - cpu,
                "python": sys.version.split()[0],
            }
        else:
            require(episodes == data["scan"]["episodes"], "changed extraction")
    counts, missing, charges = check(data)
    if args.pack:
        write(args.file, data)
    print("pairs", dict(sorted(counts.items())))
    print("omitted", missing)
    print("input preparation seconds", data["preparation"]["seconds"])
    print("process totals", dict(charges))


if __name__ == "__main__":
    main()
