"""Recount both upstream test passes and the broader reference comparison for every join."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_alignment import duration
from .verify_factors import PUBLIC, previous, unpack
from .verify_fresh import RESULTS, read_gz, write

CASE = "19783"
GRADES = RESULTS / "factor-grades.json.gz"
SEAL = "7d96afe168eefd643fa8974de4226938632e502d95beecdbde0109b966d2b8ea"
GROUPS = ["left", "right", "chain", "sandwich", "adjoint"] * 38 + ["generic"] * 57 + ["render"] * 19
REFERENCE = "00ca890a62d06358b256d5ecd762e7789f4740e66cbcb4ac4ca64e92786cc602"
BASE = "5957e80dce887a157ef78360326da89ed12d839625cb3d2e595cdb0e5d5015b2"


def pack(folder):
    path = folder / CASE
    panel = path / "panel"
    return {
        "gates": {
            f.stem.removeprefix("grade-"): read(f) for f in sorted(path.glob("grade-*.json"))
        },
        "panel": {f.stem: read(f) for f in sorted(panel.glob("*.json"))},
    }


def charge(row, execution):
    detail = row["charge"]
    require(
        detail.keys() == {"seconds", "cpu"}
        and all(
            duration(detail[k]) and duration(execution[k]) and detail[k] >= execution[k]
            for k in detail
        ),
        "invalid charge",
    )
    return Counter(detail)


def valid_hash(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def verify(record, data):
    require(sha(record) == SEAL, "public selection changed")
    pin, table, points = unpack(CASE, record)
    nominees = {table[p]["tree"]: table[p] for p in points if table[p]["bits"] == 15}
    old = previous(CASE)
    earlier = read(RESULTS / "challenge.json")[CASE]
    pool = set(pin["inputs"]) | {pin["base"]}
    require(
        len(nominees) == 15
        and pool.isdisjoint(nominees)
        and old["positive"]["passed"]
        and all(not old["gates"][key]["passed"] for key in pool)
        and {r["tree"] for r in old["probes"]} & nominees.keys()
        == {earlier["answers"]["production/paired"]},
        "changed controls or exposure",
    )
    gates, panel = data["gates"], data["panel"]
    keys = {f"{k}-{i}" for i in range(2) for k in nominees}
    require(
        gates.keys() == keys and panel.keys() == keys | {"reference", "base", "pin", "setup"},
        "missing or extra grades",
    )
    require(
        panel["pin"]
        == {"public": SEAL, "observer": sha((ROOT / "challenge_cases.py").read_bytes())}
        and panel["pin"]["observer"] == earlier["script"],
        "different observer",
    )
    ref = panel["reference"]["calls"]
    require(sha(ref) == REFERENCE and sha(panel["base"]["calls"]) == BASE, "altered controls")
    require(
        panel["base"]["tree"] == pin["base"]
        and panel["base"]["patch"] == table[points[0]]["patch"],
        "base identity",
    )
    costs = {"panel": charge({"charge": panel["setup"]}, panel["setup"]), "upstream": Counter()}
    diff = {}
    for label in ["base", "reference", *sorted(keys)]:
        r = panel[label]
        require(
            r.keys() == {"tree", "patch", "execution", "charge", "calls"}
            and valid_hash(r["tree"])
            and valid_hash(r["patch"])
            and r["execution"].keys() == {"cpu", "seconds"},
            "invalid comparison record",
        )
        costs["panel"].update(charge(r, r["execution"]))
        calls = r["calls"]
        require(
            [group for group, _, _ in calls] == GROUPS
            and all(kind in {"value", "error"} and valid_hash(val) for _, kind, val in calls),
            "panel order",
        )
        failures = Counter(a[0] for a, b in zip(calls, ref, strict=True) if a != b)
        if r["tree"] in earlier["cases"]:
            require(
                earlier["cases"][r["tree"]]["mismatches"] == failures,
                "historical comparison changed",
            )
        diff[label] = failures
        if label in ("reference", "base"):
            continue
        key = label.split("-")[0]
        gate = gates[label]
        require(
            key == r["tree"] == gate["tree"]
            and gate["patch"] == r["patch"] == nominees[key]["patch"],
            "different nominee",
        )
        require(
            gate.keys()
            == {
                "charge",
                "cpu",
                "errors",
                "executed",
                "failed",
                "log_digest",
                "passed",
                "patch",
                "seconds",
                "skipped",
                "tree",
            }
            and gate["passed"] is True
            and gate["executed"] == 6
            and gate["skipped"] == 0
            and gate["failed"] == gate["errors"] == []
            # unittest.TextTestRunner includes elapsed time in the log.
            and valid_hash(gate["log_digest"]),
            "upstream result changed",
        )
        costs["upstream"].update(charge(gate, gate))
    by_point = {}
    variants = {}
    for key, row in nominees.items():
        a, b = key + "-0", key + "-1"
        require(panel[a]["calls"] == panel[b]["calls"], "unstable observation")
        point = tuple(row["point"])
        by_point[point] = sum(diff[a].values())
        variants.setdefault(sha(panel[a]["calls"]), []).append(point)
    return {
        "base_differences": dict(diff["base"]),
        "upstream_passed_twice": len(nominees),
        "matching_reference_twice": sum(v == 0 for v in by_point.values()),
        "disagreements": {str(k): v for k, v in by_point.items() if v},
        "observed_classes": variants,
        "cost": costs,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--grades", type=Path, default=GRADES)
    a = p.parse_args()
    public = read_gz(PUBLIC)[CASE]
    if a.pack:
        data = pack(a.pack)
        verify(public, data)
        write(a.grades, data)
    print(json.dumps(verify(public, read_gz(a.grades)), indent=2))


if __name__ == "__main__":
    main()
