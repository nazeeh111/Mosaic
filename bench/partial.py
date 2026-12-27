"""Prepare all twelve assigned tasks without running submitted code during download."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from mosaic.adapters import _mini
from mosaic.workspace import digest

from . import exposure
from .evidence import read, save
from .native import apply_bytes
from .partition_study import HERE, TASKS, checkout, get_tree, invoke, restore
from .sources import DATA, apply, manifest, prepare, read_predictions, source
from .study import atomic, patch

ROOT = DATA / "partial"
CONFIG = read(HERE / "partial-input.json")
ORDER = (
    "13212",
    "11820",
    "13406",
    "13512",
    "15563",
    "16263",
    "11400",
    "11477",
    "13195",
    "14140",
    "15022",
    "15629",
)


def fetch(case):
    task = CONFIG[case]
    pin = read(HERE / "regression-states.json")["archives"]["verified"]
    prepare({"tasks": CONFIG}, case)
    instance = task["id"]
    url = f"https://raw.githubusercontent.com/SWE-bench/{pin['repo']}/{pin['revision']}"
    body = source(f"{url}/logs/{instance}/patch.diff", task["patch"], ROOT / (case + ".patch"))
    data = source(f"{url}/trajs/{instance}.traj.json", task["trace"], ROOT / (case + ".trace"))
    events, info = _mini(json.loads(data), task["paths"])
    paths = re.findall(r"^(?:\+\+\+ b/|--- a/)([^\r\n\t]+)", body.decode(), re.MULTILINE)
    if not events or events[-1][0] != "terminal" or events[-1][1].strip() != body.decode().strip():
        raise ValueError("submitted patch differs from the trajectory")
    if (
        sorted(set(paths)) != task["paths"]
        or not 1 <= len(set(paths)) <= 4
        or not all(p.startswith("django/") and p.endswith(".py") for p in paths)
    ):
        raise ValueError("unexpected file set")
    report_path = DATA / "regression-states/verified" / (instance + ".json")
    from .regression_states import inspect

    summary = read(HERE / "results/regression-states.json")["verified"][instance]
    report = inspect(report_path.parent, pin, instance, {"api_calls": info["api_calls"]})
    if report != summary:
        raise ValueError("archived report drift")
    labels = read(report_path)[instance]["tests_status"]
    return body, info, labels


def upstream(case):
    # Only the calibration subprocess sees the upstream source edits.
    blocks = []
    for item in read(DATA / "upstream" / (case + ".files")):
        p = item["filename"]
        if p.startswith("django/") and p.endswith(".py"):
            if item["status"] != "modified":
                raise ValueError("unsupported control")
            blocks.append(f"--- a/{p}\n+++ b/{p}\n" + item["patch"] + "\n")
    if not blocks:
        raise ValueError("missing control")
    return "".join(blocks).encode()


def version(case):
    return digest(
        {
            "case": CONFIG[case],
            "drivers": {
                n: digest((HERE / (n + ".py")).read_bytes())
                for n in [
                    "partial",
                    "partial_driver",
                    "partition_driver",
                    "partition_study",
                    "line_profile",
                    "exposure",
                    "influence",
                ]
            },
        }
    )


def calibrate(case, out):
    supplied, info, labels = fetch(case)
    target = sorted(labels["FAIL_TO_PASS"]["failure"] + labels["FAIL_TO_PASS"]["success"])
    history = sorted(labels["PASS_TO_PASS"]["success"])
    if not history or not target or set(target) & set(history) or labels["PASS_TO_PASS"]["failure"]:
        raise ValueError("unexpected label split")
    out.mkdir(exist_ok=True, parents=True)
    identity = version(case)
    receipt = out / "calibration.json"
    if receipt.is_file():
        result = read(receipt)
        if result["identity"] != identity:
            raise ValueError("use a fresh calibration directory")
        return result
    result = {
        "identity": identity,
        "case": case,
        "status": "unscored",
        "calls": info["api_calls"],
        "price_field": info["provider_cost_field"],
        "price_usd": None,
        "observed_span": info["observed_span"],
        "evidence": {},
        "target_names": target,
        "full_names": target + history,
    }

    def measure(root, stage, key, tree):
        name = stage + "-" + key
        path = out / (name + ".json")
        if not path.exists():
            record = invoke(
                case,
                root,
                {
                    "names": target if stage == "probe" else target + history,
                    "modules": CONFIG[case]["modules"],
                },
            )
            record.update(identity=identity, tree=key, mode=stage)
            if tree is not None:
                record["patch"] = digest(patch(base, tree))
                if get_tree(root, case) != tree:
                    raise ValueError("mutated control")
            atomic(path, record)
        raw = read(path)
        if raw["identity"] != identity or (raw["tree"], raw["mode"]) != (key, stage):
            raise ValueError("changed control")
        item = {
            k: v
            for k, v in raw.items()
            if k not in ("tail", "labels", "identity", "failed", "error")
        }
        if "error" in raw:
            item.update(error_digest=digest(raw["error"]), passed=None)
        result["evidence"][name] = item
        print(
            case,
            stage,
            key[:7],
            len(raw.get("passed", {})),
            len(raw.get("failed", [])),
            len(raw.get("skipped", [])),
            str(raw.get("error", ""))[-125:],
            flush=True,
        )
        return raw

    with checkout(case) as root:
        base = get_tree(root, case)
        donor = apply(base, supplied.decode())
        result.update(base=digest(base), submitted=digest(donor))
        runs = {}
        for tree in (base, donor):
            restore(root, tree)
            key = digest(tree)
            runs[key] = {stage: measure(root, stage, key, tree) for stage in ("gate", "probe")}
        restore(root, base)
        changes = upstream(case)
        apply_bytes(root, changes)
        result["reference_patch"] = digest(changes)
        gold = {stage: measure(root, stage, digest(changes), None) for stage in ("gate", "probe")}

    why = []
    a, b = runs[result["base"]], runs[result["submitted"]]
    for stage, attr in (("gate", "full"), ("probe", "public")):
        comparisons = (a[stage], b[stage], gold[stage])
        if any("error" in v for v in comparisons):
            why.append(stage + " setup")
            continue
        skipped = set(a[stage]["skipped"])
        if any(set(v["skipped"]) != skipped for v in comparisons):
            why.append(stage + " changing skips")
        if any(v["labels"] != a[stage]["labels"] for v in comparisons):
            why.append(stage + " label drift")
        result[attr] = sorted(a[stage]["passed"])
        if (
            not result[attr]
            or all(a[stage]["passed"].values())
            or not all(gold[stage]["passed"].values())
        ):
            why.append(stage + " calibration")
        if stage == "probe":
            values = b[stage]["passed"].values()
            if not any(values) or all(values):
                why.append("no partial target")
            if skipped:
                why.append("skipped target")
    if not why:
        if not set(result["public"]) < set(result["full"]):
            why.append("missing reserved test")
        for control in (a, b, gold):
            if not control["probe"]["passed"].items() <= control["gate"]["passed"].items():
                why.append("public test drift")
        if not all(ok for k, ok in a["gate"]["passed"].items() if k not in result["public"]):
            why.append("non-green history on base")
    result["why"] = sorted(set(why))
    result["status"] = "ready" if not why else "unscored"
    atomic(receipt, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["fetch", "calibrate", "run", "evidence"])
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--root", type=Path, default=ROOT / "study")
    args = parser.parse_args()
    cases = args.cases or list(ORDER)
    if set(cases) - CONFIG.keys() or len(set(cases)) != len(cases):
        parser.error("unknown or duplicate case")
    TASKS.update(CONFIG)
    if args.stage == "evidence":
        rows = []
        for case in ORDER:
            directory = args.root / case
            row = read(directory / "calibration.json")
            if row["status"] == "ready":
                row["result"] = read(directory / "results.json")
                row["status"] = "scored"
            rows.append(row)
        save(args.root / "summary.jsonl", rows, lines=True)
        return
    if args.stage == "fetch":
        for _ in read_predictions(manifest(expanded=True), download=True):
            pass
    if args.stage in ("fetch", "run"):
        pools = exposure.pools(cases)
    for c in cases:
        folder = args.root / c
        if args.stage == "fetch":
            fetch(c)
            review = ROOT / "review" / c
            review.mkdir(parents=True, exist_ok=True)
            for n, row in pools[c].items():
                if "patch" in row:
                    dest = review / (n + ".patch")
                    if dest.is_file() and dest.read_bytes() != row["patch"].encode():
                        raise ValueError("changed submission")
                    dest.write_bytes(row["patch"].encode())
            print(c, "ready for review", flush=True)
            continue
        control = calibrate(c, folder)
        print(c, control["status"], control["why"], flush=True)
        if args.stage == "run" and control["status"] == "ready":
            result = exposure.product(c, pools[c], folder, prepared=control)
            print(c, "complete", len(result["inputs"]), flush=True)


if __name__ == "__main__":
    main()
