"""Validate both rounds of nominations and compare archived edits, including exclusions."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .rebuild_django import archive, submit, syntax
from .verify_fresh import RESULTS, read_gz, write
from .verify_receivers import PUBLIC, charge
from .verify_receivers import verify as validate_public
from .verify_recovery import unpack, verified

GRADES = RESULTS / "receiver-grade.json.gz"
SELECTED = "b6e6dceef1f6ef855ad8709c1850bacd7c231697d55df8effa932b8bfde923e3"
PINS = {
    "12489": (
        "dc93963e4c19d5485fdbfee996226751a44b1b24ef43345a7bf0bc83cb6abb9a",
        "31928aa58a56e04a3c2137232678ca14ec9e73fd2a89789201a38bbf46aaaa22",
        "379e683070d035a0906ea05604fd0eefadd325d71caab26dbf0ecbd1120d1310",
        10,
    ),
    "14034": (
        "5eb05252277c6986eab7075ee5e90bd7d23ffb6c9f755d276ccce9aa69bb79ca",
        "628d1f0ca3ab6095285cf36be845cfdd67db1118e180116b115ca01de39cfcc4",
        "58aa0399fb3c724d8fd2d87f615b618f88fe998c2b28820f4cf732dec32e269c",
        13,
    ),
}


def pack(folder):
    output = {}
    for case in PINS:
        root = folder / case / "grade"
        entries = {}
        for f in root.glob("*.json"):
            if f.stem in ("setup", "pin"):
                continue
            r = read(f)
            for stage in ("panel", "upstream"):
                if stage in r:
                    r[stage].pop("tail", None)
            entries[f.stem] = r
        output[case] = {
            "pin": read(root / "pin.json"),
            "setup": read(root / "setup.json"),
            "records": entries,
        }
    return output


def check_stage(case, row):
    upstream = row["upstream"]
    result = upstream["result"]
    status = None
    if result.get("setup") == "error":
        require(
            case == "12489" and result.get("exception") == "ValueError" and upstream["exit"] == 1,
            "unknown load failure",
        )
    else:
        require(
            upstream["exit"] == 0
            and result.get("setup") == "ok"
            and result["executed"] == PINS[case][3]
            and result["skipped"] == []
            and result["passed"] is not bool(result["failed"] or result["errors"]),
            "invalid upstream measurement",
        )
        status = result["passed"]
    stages = [upstream]
    if "panel" in row:
        panel = row["panel"]
        stages.append(panel)
        p = panel["result"]
        if case == "12489":
            expected = dict.fromkeys(
                ["cancel", "construct", "copy", "inverse", "resize", "square", "zero"], 99
            )
            expected["compose"] = 1851
            require(
                p["counts"] == expected
                and panel["exit"] == 0
                and all(
                    type(v) is int and 0 < v <= expected[name.split("/")[0]]
                    for name, v in p["failures"].items()
                ),
                "incomplete permutation panel",
            )
        else:
            require(
                p["setup"] == "ok"
                and p["tests"].keys()
                == {
                    "mixed",
                    "reversed_order",
                    "optional",
                    "siblings",
                    "stability",
                    "submitted",
                    "controls",
                }
                and all(type(b) is bool for b in p["tests"].values())
                and p["passed"] is all(p["tests"].values())
                and panel["exit"] == int(not p["passed"]),
                "incomplete widget panel",
            )
    total = charge(row["charge"])
    used = Counter()
    for stage in stages:
        require(
            set(stage) == {"log", "result", "exit", "timing"} and len(stage["log"]) == 64,
            "unexpected process record",
        )
        used.update(charge(stage["timing"]))
    require(all(used[k] <= total[k] for k in used), "process cost exceeded total")
    return status


def verify(public, data):
    require(sha(public) == SELECTED and data.keys() == PINS.keys(), "public results changed")
    summaries = validate_public(public)
    results = {}
    for case, group in data.items():
        rec = group["records"]
        pin = group["pin"]
        want, test, ref, _ = PINS[case]
        require(
            sha(pin) == want
            and pin["selection"] == SELECTED
            and sha((ROOT / "receiver_grade.py").read_bytes()) == pin["driver"]
            and all(
                sha((ROOT / "fixtures" / name).read_bytes()) == h
                for name, h in pin["files"].items()
            ),
            "changed grade driver",
        )
        s = public[case]
        inputs = set(s["pool"]["trees"][1:])
        winners = summaries[case]["passes"]
        trials = {f"{k}-{j}" for k in winners for j in range(2)}
        require(rec.keys() == inputs | trials | {"base", "reference"}, "missing or extra trials")
        totals = charge(group["setup"])
        counts = Counter()
        labels = {}
        for label, r in rec.items():
            require(
                test == r["tests"] and ("panel" in r) == (label not in inputs), "wrong test context"
            )
            if label == "reference":
                require(r["tree"] == ref, "reference mismatch")
            else:
                key = s["pool"]["base"] if label == "base" else label.split("-")[0]
                require(
                    r["tree"] == key and r["patch"] == s["measurements"][key]["patch"],
                    "different program",
                )
            labels[label] = check_stage(case, r)
            totals.update(r["charge"])
            if label in inputs:
                counts[{None: "unavailable", True: "passed", False: "failed"}[labels[label]]] += 1
        require(
            labels["base"] is False and labels["reference"] is True and not counts["passed"],
            "different controls",
        )
        for key in winners:
            a, b = rec[key + "-0"], rec[key + "-1"]
            require(
                all(labels[key + "-" + str(i)] is True for i in range(2))
                and all(
                    a[stage]["result"] == b[stage]["result"] for stage in ("upstream", "panel")
                ),
                "grade drift",
            )
            panel = a["panel"]["result"]
            require(
                not panel["failures"] if case == "12489" else panel["passed"],
                "extra check rejected proposal",
            )
        refpanel = rec["reference"]["panel"]["result"]
        basepanel = rec["base"]["panel"]["result"]
        if case == "12489":
            require(
                refpanel["failures"] == {"copy/TypeError": 66}
                and sum(basepanel["failures"].values()) == 1630,
                "changed list control",
            )
        else:
            require(
                refpanel["passed"] and sum(basepanel["tests"].values()) == 2, "changed form control"
            )
        results[case] = {
            "originals": counts,
            "confirmed": winners,
            "checks_per_program": PINS[case][-1],
            "grade_cost": totals,
            "primary": s["plan"]["reasons"]["pool"]["tree"],
        }
    return results


def compare(data, folder, public, checked):
    """Use a second archive reader and Git to project one affected file at a time."""
    cases = {c: r["pool"]["task"] for c, r in public.items()}
    base = {}
    for case, task in cases.items():
        raw = verified(data / "upstream" / (case + ".tar.gz"), task["archive"])
        originals = unpack(raw, task["paths"])
        base[case] = {p: v.decode() for p, v in originals.items()}
        require(sha(base[case]) == public[case]["pool"]["base"], "incorrect original bytes")
    rows = {c: {} for c in cases}
    for c, name, attempts, resolved in archive(data, cases):
        require(len(attempts) == 1 and not resolved, "different source status")
        delta = (attempts[0].get("model_patch") or "").encode()
        prior = public[c]["pool"]["pool"][name]
        require((sha(delta) if delta else None) == prior["sha256"], "patch hash changed")
        tree = dict(base[c])
        details = {}
        for path, content in tree.items():
            with tempfile.TemporaryDirectory(prefix="mosaic-compare-") as tmp:
                status, value = submit(Path(tmp).resolve(), {path: content.encode()}, delta)
            details[path] = status
            if value:
                tree[path] = value[path].decode()
        if "tree" in prior:
            require(prior["tree"] == sha(tree), "different input")
        entry = {"paths": details}
        if "unapplied" not in details.values() and "applied" in details.values():
            entry["tree"] = sha(tree)
            entry["ast"] = {p: syntax(v.encode()) for p, v in tree.items()}
        rows[c][name] = entry
    results = {}
    for case, entries in rows.items():
        require(len(entries) == 30, "incomplete comparison")
        comparable = [v for v in entries.values() if "tree" in v]
        summary = {}
        for key in checked[case]["confirmed"]:
            tree = read(folder / case / "trees" / (key + ".json"))
            require(sha(tree) == key, "changed nomination")
            signature = {p: syntax(v.encode()) for p, v in tree.items()}
            require(all(signature.values()), "invalid syntax")
            summary[key] = {
                "same_bytes": sum(v["tree"] == key for v in comparable),
                "same_syntax": sum(v["ast"] == signature for v in comparable),
            }
        results[case] = {"comparable": len(comparable), "matches": summary, "records": entries}
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--grades", type=Path, default=GRADES)
    p.add_argument(
        "--compare", type=Path, help="archive root containing pred, result, upstream and receivers"
    )
    a = p.parse_args()
    public = read_gz(PUBLIC)
    if a.pack:
        data = pack(a.pack)
        verify(public, data)
        write(a.grades, data)
    checked = verify(public, read_gz(a.grades))
    print(json.dumps(checked, indent=2), flush=True)
    if a.compare:
        summary = compare(a.compare, a.compare / "receivers", public, checked)
        for case, row in summary.items():
            print(case, row["comparable"], row["matches"])


if __name__ == "__main__":
    main()
