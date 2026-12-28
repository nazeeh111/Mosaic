"""Check the archived printer experiment offline, without Mosaic or a SymPy import."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .visitor_grid import score
from .visitor_wide import score as wide_score

RESULT = ROOT / "results/visitors.json.gz"
NAMES = ("str", "str-product", "pretty", "pretty-product", "latex", "latex-product", "sum")
STAGES = (
    ("plan", "selection", "joint"),
    ("retry", "retry-selection", "revised"),
    ("final-plan", "final-selection", "combined"),
)
SUITES = {"grid": 384, "wide": 744, "modules": 316, "compat": 4}


def load(path=RESULT):
    return json.loads(gzip.decompress(path.read_bytes()))


def pack(folder):
    data = {}
    for filename in sorted(folder.glob("*.json")):
        key = filename.stem
        row = read(filename)
        if key.startswith(("gate-", "repeat-")):
            # Local traceback tails contain private paths. Preserve their original
            # record digest while publishing every per-method outcome and charge.
            row["record"] = sha(row)
            row.pop("tail", None)
        data[key] = row
    return data


def originals():
    return {
        row["instance"].rsplit("-", 1)[-1]: row
        for name in ("production", "transfer")
        for line in (ROOT / "results" / (name + ".jsonl")).read_bytes().splitlines()
        if (row := json.loads(line))
    }


def amount(records):
    return {
        "calls": len(records),
        **{k: round(sum(x[k] for x in records), 3) for k in ("seconds", "cpu")},
    }


def verify(data):
    history = originals()
    study = history["14248"]
    inputs = {x["tree"] for x in study["pool"].values() if "tree" in x}
    plan = data["plan"]
    require(plan["base"] == study["base"] and plan["original"] == sha(study), "historical study")
    require(len(inputs) == 10 and set(plan["inputs"]) == inputs, "donor pool")
    owners = {p["owner"] for p in plan["parts"]}
    require(len(owners) == 2 and owners <= inputs, "contributing versions")
    require(all(study["gates"][k]["passed"] is False for k in inputs | {plan["base"]}), "prior win")
    require(all(not m["accepted"] for m in study["methods"].values()), "wrong competitors")
    labels = {"base": plan["base"], **{"donor-" + k[:8]: k for k in owners}}
    for tag, script in [
        ("plan", "visitors"),
        ("retry", "visitor_retry"),
        ("final-plan", "visitor_finish"),
    ]:
        require(
            data[tag]["version"] == sha((ROOT / (script + ".py")).read_bytes()),
            "different generator",
        )
    observations = {}
    require(
        data["retry"]["initial"] == sha(plan) and data["final-plan"]["prior"] == sha(data["retry"]),
        "plan chain",
    )
    used = set()
    for case, r in history.items():
        key = case + "-scan"
        used.add(key)
        scan = data[key]
        require(sha(r) == scan["trial"] and scan["case"] == case, "scan origin")
        expected = {v["tree"] for v in r["pool"].values() if "tree" in v}
        require(len(expected) == scan["inputs"], "scan inputs")
        require(scan["matches"] == (5 if case == "14248" else 0), "activation")
    accepted = set()
    primary = []
    for filename, receipt, label in STAGES:
        trial = data[filename]
        used.update((filename, receipt))
        selection = data[receipt]
        choice = trial["proposals"][label]["tree"]
        probe = data["probe-" + choice]
        require(choice == selection["answer"] and probe["bits"] == 127, "new proposal")
        require(
            selection["plan"] == sha(trial) and selection["first"] == sha(probe), "public decision"
        )
        require(choice not in inputs and choice != plan["base"], "original selected")
        labels[label] = choice
        for name, item in trial["proposals"].items():
            k = item["tree"]
            if name.startswith("withdraw-"):
                require(k == plan["base"], "withdrawal")
            if name.startswith("only-"):
                labels[name] = k
            reports = []
            for stage in ("probe", "gate", "repeat"):
                key = stage + "-" + k
                if stage == "repeat" and not reports[1]["passed"]:
                    require(key not in data, "unplanned repeat")
                    continue
                row = data[key]
                require(
                    (row["tree"], row["patch"], row["stage"]) == (k, item["patch"], stage),
                    "artifact mismatch",
                )
                require(0 <= row["seconds"] <= row["elapsed"] and row["cpu"] >= 0, "invalid charge")
                if stage == "probe":
                    require(
                        set(row["checks"]) == set(NAMES)
                        and row["bits"]
                        == sum(1 << i for i, l in enumerate(NAMES) if row["checks"][l]),
                        "wrong bits",
                    )
                else:
                    require(row["executed"] == 12 and row["skipped"] == 0, "partial grade")
                    require(
                        row["passed"] == (not row["failed"] and not row["errors"]), "test verdict"
                    )
                used.add(key)
                reports.append(row)
            observations[k] = reports
            if name == label:
                primary.extend(reports)
            if reports[1]["passed"]:
                require(reports[2]["passed"], "unstable proposal")
                accepted.add(k)
            if name.startswith(("without-", "drop-")) or name in {
                "children",
                "parents",
                "delegate",
            }:
                require(
                    reports[0]["bits"] != 127 and not reports[1]["passed"], "successful ablation"
                )
    require(
        len(observations) == 18
        and accepted == {labels[k] for k in ("revised", "combined", "only-0", "only-2")},
        "unexpected solution set",
    )
    require(
        data["gate-" + labels["joint"]]["record"] == data["retry"]["rejection"], "missing rejection"
    )
    reference = data["grid-reference"]["tree"]
    require(reference not in inputs | set(observations), "reference reused")
    labels["reference"] = reference
    sources = {"base", "revised", "combined", "reference"}
    suite_totals = {}
    comparisons = {}
    for suite, count in SUITES.items():
        names = set(sources)
        if suite in ("modules", "grid"):
            names.update(k for k in labels if k.startswith("donor-") or k == "joint")
        if suite == "grid":
            names.update(("only-0", "only-2"))
        names.update(
            k + "-repeat"
            for k in ("reference", "combined", "revised")
            if k != "revised" or suite in ("modules", "grid")
        )
        reference_data = data[suite + "-reference"]["values"]
        records = []
        by_name = {}
        for name in sorted(names):
            actual = name.removesuffix("-repeat")
            key = suite + "-" + name
            r = data[key]
            used.add(key)
            require(r["tree"] == labels[actual], "changed checkout")
            require(
                r["identity"]["script"] == sha((ROOT / ("visitor_" + suite + ".py")).read_bytes()),
                "different fixture",
            )
            values = r["values"]
            require(
                values.keys() == reference_data.keys() and len(values) == count, "incomplete check"
            )
            if name != actual:
                require(values == data[suite + "-" + actual]["values"], "repeat disagreement")
            if suite in ("grid", "wide"):
                detail = score(values) if suite == "grid" else wide_score(values)
                tally = {k: len(v) for k, v in detail.items()}
            else:
                tally = Counter(map(str, values.values()))
            differences = sum(v != reference_data[k] for k, v in values.items())
            if actual == "combined":
                require(not differences, "unexpected difference")
                if suite in ("wide", "grid"):
                    require(not any(tally.values()), "invalid expression")
                elif suite == "modules":
                    require(
                        tally == {"passed": 309, "excluded-XFAIL": 3, "ValueError": 4},
                        "module score",
                    )
                else:
                    require(
                        set(values)
                        == {
                            k
                            for k, v in data["modules-combined"]["values"].items()
                            if v == "ValueError"
                        }
                        and min(values.values()) > 0,
                        "wrong compatibility case",
                    )
            by_name[name] = {"differences": differences, **tally}
            records.append(r)
        suite_totals[suite] = amount(records)
        comparisons[suite] = by_name
    require(used == set(data), "unaccounted observations")
    prior = [r for r in study["probes"] if r["tree"] in inputs | {plan["base"]}]
    require(len(prior) == 11, "missing initial probes")
    prior.extend(study["gates"][k] for k in sorted(inputs | {plan["base"]}))
    all_trials = [v for records in observations.values() for v in records]
    return {
        "original": amount(prior),
        "selections": amount(primary),
        "trials": amount(all_trials),
        "extra": suite_totals,
        "comparisons": comparisons,
        "generation": sum(data[name]["generation"] for name, _, _ in STAGES),
        "setup": sum(data[name]["setup"] for name, _, _ in STAGES),
        "scan": sum(data[c + "-scan"]["setup"] + data[c + "-scan"]["generation"] for c in history),
        "including_checkouts": sum(x["elapsed"] for x in all_trials),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, help="fresh measurement directory")
    p.add_argument("--file", type=Path, default=RESULT)
    args = p.parse_args()
    data = pack(args.pack) if args.pack else load(args.file)
    result = verify(data)
    if args.pack:
        raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        require(
            not any(
                x in raw for x in [b"/Users/", b"/private/", b"/home/", b"API_KEY", b"@localhost"]
            ),
            "local path in data",
        )
        with args.file.open("xb") as out:
            out.write(gzip.compress(raw, mtime=0))
        require(load(args.file) == data, "failed round trip")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
