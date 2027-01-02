"""Compare input IDs with archived outcome labels, without reinterpreting a local pass as Recovery@1."""

from __future__ import annotations

import argparse
import csv
import io
from collections import Counter
from pathlib import Path

from .evidence import require
from .pcrr_decisions import persist
from .pcrr_gate import FROZEN, LOCK
from .pcrr_inputs import REV, obtain, roster

TABLES = {
    "Qwen3-Coder": (
        "recovery_results_67",
        "ae8030e964e065b98f7ed20280bdf1b425a2873d57b1d1e5d13d2f1324a2d010",
    ),
    "Gemini Flash": (
        "gemini_flash_anchored_full67_results",
        "4c0b66ad489bb4e09625886be616cd9eea525649d511171231b39390a8a60baa",
    ),
    "MiniMax M2.5": (
        "minimax_m2_5_anchored_results",
        "e2350f7147d6ebe0d906e36230ed28658b2b1190ba80ea95ab9edae9b9ca8e67",
    ),
    "DeepSeek v3.2": (
        "deepseek_full_results",
        "b9c4897606de00a268ede4c3b3ca373f690b83b8edfeb700b349bdd9e8db3877",
    ),
}


def read_table(folder, name, pin, fetch):
    file = name + ".csv"
    url = f"https://huggingface.co/datasets/DataRepo/pcrr-artifact/resolve/{REV}/results/{file}"
    data = obtain(folder / "external" / file, url, fetch, expected=pin)
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def compare(folder, fetch=False):
    ts = roster(folder / "data")
    labels = {name: k for k, t in ts.items() for name in t["states"]}
    selected = {name for name, k in labels.items() if k in LOCK}
    observed = {name for item in FROZEN["assignments"] for name in item["versions"]}
    require(len(selected) == 35 and len(observed) == 28 and observed < selected, "local cohort")
    results = {}
    for model, (name, checksum) in TABLES.items():
        data = read_table(folder, name, checksum, fetch)
        require(len(data) == 134, "model cohort")
        for row in data:
            k = row["instance_id"]
            who = row["pcrr_id"]
            require(
                labels[who] == k
                and row.get("candidate_patch_hash", ts[k]["states"][who]) == ts[k]["states"][who],
                "wrong source program",
            )
        results[model] = {}
        for mode in ("generic", "recovery_v2"):
            group = [r for r in data if r["strategy"].endswith(mode)]
            require(
                len(group) == 67 and {r["pcrr_id"] for r in group} == labels.keys(), "strategy join"
            )
            good = {r["pcrr_id"] for r in group if r["outcome"] == "SUCCESS"}
            pos = [
                float(r["runtime_seconds"]) for r in group if float(r["runtime_seconds"] or 0) > 0
            ]
            results[model][mode] = {
                "all": dict(Counter(r["outcome"] for r in group)),
                "selected": dict(Counter(r["outcome"] for r in group if r["pcrr_id"] in selected)),
                "reproduced": dict(
                    Counter(r["outcome"] for r in group if r["pcrr_id"] in observed)
                ),
                "positive_runtime_fields": len(pos),
                "successes_in_selection": sorted(good & selected),
            }
    summary = read_table(
        folder,
        "cross_model_summary",
        "f9dedc9d252b37efc5a7c6d9c3c49d685ef8efcd34e0ef31d837259dd13f174a",
        fetch,
    )
    for row in summary:
        mode = {"Generic": "generic", "V2": "recovery_v2"}[row["strategy"]]
        model = {"DeepSeek-v3.2": "DeepSeek v3.2"}.get(row["model"], row["model"])
        require(
            abs(float(row["Recovery@1"]) * 67 - results[model][mode]["all"].get("SUCCESS", 0))
            < 1e-6,
            "summary",
        )
    return {"revision": REV, "models": results}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    out = compare(args.root.resolve(), args.fetch)
    persist(args.output, out)
    for model, methods in out["models"].items():
        print(
            model,
            [
                (
                    mode,
                    *[r[k].get("SUCCESS", 0) for k in ["all", "selected", "reproduced"]],
                    r["positive_runtime_fields"],
                )
                for mode, r in methods.items()
            ],
        )
