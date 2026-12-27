"""Independently account for the transfer experiments using only their public receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
METHODS = {"adaptive", "evolve", "paired", "transfer", "additive", "consensus"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def convert(record, *, encode):
    """Store repeated Boolean maps as hex, bit i indexing the sorted method ID list."""
    for group in (record, record.get("result", {})):
        for item in group.get("evidence", {}).values():
            label = "public" if item["mode"] in ("probe", "profile") else "full"
            names = record.get(label)
            values = item["passed"]
            if not names or values is None:
                continue
            if encode and sorted(values) == names:
                require(all(type(x) is bool for x in values.values()), "non-Boolean observation")
                item["passed"] = hex(sum(1 << i for i, n in enumerate(names) if values[n]))
            if not encode and isinstance(values, str):
                mask = int(values, 16)
                require(0 <= mask < (1 << len(names)), "oversize mask")
                item["passed"] = {n: bool(mask & (1 << i)) for i, n in enumerate(names)}
    return record


def compact(file):
    dest = file.with_suffix(".compact.jsonl")
    output = []
    for row in rows(file):
        before = digest(row)
        line = json.dumps(convert(row, encode=True), sort_keys=True, separators=(",", ":"))
        require(digest(convert(json.loads(line), encode=False)) == before, "lossy record")
        output.append(line)
    dest.write_text("\n".join(output) + "\n")
    return dest


def verdict(item):
    results = item["passed"]
    return None if results is None else bool(results) and all(results.values())


def trial(result, control, totals, *, partial=False):
    evidence = result["evidence"]
    case = result["case"]
    base = result["base"]
    inputs = result["inputs"]
    eligible = result["eligibility"]
    require((base, result["submitted"]) == (control["base"], control["submitted"]), "base")
    require(len(eligible) == 30 and result["recovery_model_calls"] == 0, "population")
    require(len(inputs) == len(set(inputs)) and inputs[0] == result["submitted"], "input order")
    require(
        set(inputs) == {inputs[0], *(r["tree"] for r in eligible.values() if "tree" in r)} - {base},
        "input scope",
    )
    require(set(result["pool"]) == (METHODS | {"random"} if partial else METHODS), "methods")
    require(result["prior"] == digest(control), "prior control digest")
    visited = set()
    by_tree = {}

    def get(mode, tree):
        tag = mode + "-" + tree
        item = evidence[tag]
        visited.add(tag)
        require((item["tree"], item["mode"]) == (tree, mode), "observation identity")
        require(by_tree.setdefault(tree, item["patch"]) == item["patch"], "patch changed")
        require(
            all(math.isfinite(item[k]) and item[k] >= 0 for k in ("cpu", "seconds")), "duration"
        )
        if item.get("inherited"):
            require(item == dict(control["evidence"][tag], inherited=True), "control drift")
        values = item["passed"]
        if values is not None:
            names = control["full" if mode in ("gate", "repeat") else "public"]
            require(sorted(values) == names and names, "test coverage")
            require(all(type(x) is bool for x in values.values()), "test verdict")
        return item

    for group in ["pool"] if partial else ["one", "pool"]:
        originals = [base, *(inputs if group == "pool" else inputs[:1])]
        for name, method in result[group].items():
            counts = totals[group + "/" + name]
            trace = method["trace"]
            require(trace[: len(originals)] == originals and len(trace) == len(set(trace)), "trace")
            extra = len(trace) - len(originals)
            require(0 <= extra == method["attempts"] <= (8 if partial else 12), "proposal budget")
            probes = [get("probe", key) for key in trace]
            passing = [item["tree"] for item in probes if verdict(item)]
            answer = passing[0] if passing else None
            require(answer == method["answer"] and answer != base, "first public pass")
            selected = answer in originals
            require(not answer or (not extra if selected else answer == trace[-1]), "late stop")
            want_profiles = name == "transfer" and not (partial and selected)
            require(method["profiled"] == (originals if want_profiles else []), "profile set")
            profiles = [get("profile", key) for key in method["profiled"]]
            for profile, probe in zip(profiles, probes):
                if profile["passed"] is not None and probe["passed"] is not None:
                    require(profile["passed"] == probe["passed"], "profile drift")
            gates = [get("gate", key) for key in originals]
            failed = all(verdict(r) is False for r in gates)
            require(failed == method["all_failed"], "ungraded input")
            accepted = False
            if answer:
                gate = get("gate", answer)
                if not selected:
                    gates.append(gate)
                if verdict(gate):
                    gates.append(get("repeat", answer))
                    accepted = bool(verdict(gates[-1]))
            fresh = bool(accepted and failed and not selected)
            require(accepted == method["accepted"] and fresh == method["novel"], "recovery credit")
            require(math.isfinite(method["planner_s"]) and method["planner_s"] >= 0, "planner")
            counts.update(
                tasks=1,
                attempted=bool(extra),
                extra=extra,
                answers=bool(answer),
                accepted=accepted,
                selected=selected and accepted,
                novel=fresh,
                seconds=method["planner_s"],
                unknown=sum(verdict(p) is None for p in probes),
            )
            for field, records in (("probes", probes), ("profiling", profiles), ("audit", gates)):
                claim = method[field]
                require(claim["calls"] == len(records), "call count")
                counts[field] += len(records)
                for key in ("seconds", "cpu"):
                    cost = sum(v[key] for v in records)
                    require(math.isclose(claim[key], cost), f"{case}: wrong {field} {key}")
                    counts[key] += cost
            if "additional" in method:
                for key in ("seconds", "cpu"):
                    counts["supplement_" + key] += method["additional"][key]
    require(visited == evidence.keys(), "unaccounted observations")


def verify(path, *, partial=False):
    totals = defaultdict(Counter)
    controls = {r["case"]: r for r in rows(RESULTS / "partition.jsonl")} if not partial else {}
    seen = set()
    for item in rows(path):
        case = item["case"]
        require(case not in seen, "duplicate assignment")
        seen.add(case)
        if partial:
            control = convert(item, encode=False)
            result = control.pop("result", None)
            if control["status"] == "unscored":
                require(control["why"] and not result, "unscored assignment")
                continue
            require(control["status"] == "scored" and result and not control["why"], "calibration")
            control["status"] = "ready"
            for stage in ("probe", "gate"):
                require(
                    verdict(control["evidence"][stage + "-" + control["reference_patch"]]),
                    "positive control",
                )
                require(
                    verdict(control["evidence"][stage + "-" + control["base"]]) is False,
                    "negative control",
                )
        else:
            result, control = item, controls[case]
        require(result["case"] == case, "wrong assignment")
        trial(result, control, totals, partial=partial)
    expected = (
        set(json.loads((RESULTS.parent / "partial-input.json").read_bytes()))
        if partial
        else {"11885", "16560", "16950"}
    )
    require(seen == expected, "assignment drift")
    return totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--partial", action="store_true")
    p.add_argument("--pack", type=Path, help="losslessly compact an uncompressed partial summary")
    args = p.parse_args()
    partial = args.partial or bool(args.pack)
    path = (
        compact(args.pack)
        if args.pack
        else RESULTS / ("partial.jsonl" if partial else "exposure.jsonl")
    )
    data = verify(path, partial=partial)
    print(json.dumps(data, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
