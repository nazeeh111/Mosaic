"""Check the frozen runtime-partition replay and retain incomplete assignments."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from mosaic.workspace import digest

from .evidence import read, require, save
from .partition_study import CAP, TASKS, charges, fetch
from .sources import DATA


def verify_scored(folder):
    summary = read(folder / "summary.json")
    sealed = read(folder / "sealed.json")
    require(summary["identity"] == digest(read(folder / "identity.json")), "trial identity")
    require(summary["case"] == folder.name, "case")
    require(
        set(summary["methods"]) == set(sealed) == {"partition", "reduce", "adaptive", "evolve"},
        "arms",
    )
    a, b = summary["base"], summary["submitted"]
    public = set(summary["public"])
    targets = set(summary["targets"])
    full = set(summary["full"])
    require(targets < public < full, "empty test split")
    db = summary["evidence"]
    for label, r in db.items():
        original = read(folder / (label + ".json"))
        require(
            all(r[k] == original[k] for k in ("tree", "patch", "cpu", "mode", "seconds")),
            "evidence",
        )
        if r["passed"] is None:
            require(
                r["mode"] == "probe" and digest(original["error"]) == r["error_digest"],
                "missing evidence",
            )
            continue
        require(original["passed"] == r["passed"] and not original["skipped"], "measured tests")
        require(
            set(r["passed"]) == (public if r["mode"] in ("probe", "profile") else full),
            "missing checks",
        )
    for tree, failed in ((a, targets), (b, public - targets)):
        for mode in ("probe", "gate"):
            values = db[mode + "-" + tree]["passed"]
            require({k for k, v in values.items() if not v} == failed, "not a partial success")
    for name, m in summary["methods"].items():
        require(sealed[name] == {k: m[k] for k in sealed[name]}, "decision changed after grading")
        keys = [v["tree"] for v in m["trace"]]
        require(len(keys) == len(set(keys)) <= CAP and not set(keys) & {a, b}, "invalid charges")
        stages = {
            "profile_cost": [
                "profile-" + k for k in (a, b) if name == "partition" and summary["sites"]
            ],
            "public_cost": ["probe-" + k for k in (a, b, *keys)],
            "grade_cost": ["gate-" + k for k in (a, b)],
        }
        for k in stages["profile_cost"]:
            require(
                db[k]["passed"] == db[k.replace("profile-", "probe-")]["passed"], "profiling drift"
            )
        winners = [
            k
            for k in keys
            if db["probe-" + k]["passed"] and all(db["probe-" + k]["passed"].values())
        ]
        answer = m["answer"]
        require(winners == ([answer] if answer else []), "answer")
        accepted = False
        if answer:
            raw = (folder / (answer + ".patch")).read_bytes()
            stages["grade_cost"].append("gate-" + answer)
            if all(db["gate-" + answer]["passed"].values()):
                stages["grade_cost"].append("repeat-" + answer)
                accepted = all(db["repeat-" + answer]["passed"].values())
            for k in ["probe-" + answer, *stages["grade_cost"][2:]]:
                require(db[k]["patch"] == digest(raw), "mismatched bytes")
        require(m["accepted"] == accepted, "acceptance")
        for field, names in stages.items():
            current = charges([db[k] for k in names])
            require(all(math.isclose(m[field][k], v) for k, v in current.items()), "cost mismatch")
    summary["status"] = "scored"
    return summary


def unscored(folder):
    """A disagreement with the archived label stays in the denominator."""
    _, stats, expected = fetch(folder.name)
    records = []
    for file in sorted(folder.glob("*-*.json")):
        entry = read(file)
        require(entry["mode"] in ("probe", "gate") and not entry.get("error"), "unrecognized grade")
        records.append(
            {k: entry[k] for k in ("tree", "mode", "cpu", "seconds", "passed", "labels", "patch")}
        )
    require(len(records) == 4 and not (folder / "sealed.json").exists(), "incomplete calibration")
    failures = [{row["labels"][k] for k, v in row["passed"].items() if not v} for row in records]
    needed = set(expected["PASS_TO_PASS"]["failure"])
    require(all(v != needed for v in failures), "expected regression mismatch")
    return {
        "case": folder.name,
        "status": "control_mismatch",
        "identity": digest(read(folder / "identity.json")),
        "reported_regressions": sorted(needed),
        "controls": records,
        "calls": stats["api_calls"],
        "observed_span": stats["observed_span"],
        "price_usd": None,
        "price_field": stats["provider_cost_field"],
        "recovery_model_calls": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=DATA / "partition-trials")
    args = p.parse_args()
    rows = [
        verify_scored(args.root / c)
        if (args.root / c / "summary.json").is_file()
        else unscored(args.root / c)
        for c in TASKS
    ]
    save(args.root / "verified.jsonl", rows, lines=True)


if __name__ == "__main__":
    main()
