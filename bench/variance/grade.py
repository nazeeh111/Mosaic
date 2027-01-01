"""Join the published test outcomes and judge picks to already frozen orders.

Only indices, numeric accounting and hashes leave this module.
"""

from __future__ import annotations

import argparse
import math
from collections import Counter
from pathlib import Path

from ..evidence import require, sha
from ..verify_fresh import read_gz, write
from .incidence import FROZEN, frozen
from .inputs import PANELS, rows

JUDGES = ("gpt", "gpt.perm", "claude", "claude.perm", "opus45")
HEURISTICS = ("random", "smallest", "largest", "medoid")


def convert_pick(pick, order, reverse):
    """Translate reversed presentation labels before mapping to content order."""
    labels = "ABCDE"[: len(order)]
    if type(pick) is not str or len(pick) != 1 or pick not in labels:
        return None
    i = labels.index(pick)
    return order[-1 - i] if reverse else order[i]


def amount(value):
    if value in ("", None):
        return None
    x = float(value)
    require(math.isfinite(x) and x >= 0, "invalid measurement")
    return x


def table(items, key):
    data = {key(x): x for x in items}
    require(len(data) == len(items), "duplicate published key")
    return data


def account(q, record, charges, control, judges):
    base = q["group_ok_mean"]
    candidates = q["candidates"]
    hashes = [sha(c["patch"].encode()) for c in candidates]
    require(
        sorted(set(hashes)) == record["patches"]
        and record["task"] == sha(q["instance_id"])
        and "".join(c["label"] for c in candidates) == "ABCDE"[: len(candidates)],
        "different displayed candidates",
    )
    order = [record["patches"].index(h) for h in hashes]
    labels = [int(r["resolved"]) for r in charges]
    require(
        all(x in (0, 1) for x in labels)
        and 0 < base < 1
        and base == sum(labels) / 5
        and int(control["n_ok"]) == sum(labels)
        and math.isclose(float(control["oracle"]), 1 - base),
        "published verdicts disagree",
    )
    linked = [None] * 5
    clipped = []
    for c, index in zip(candidates, order, strict=True):
        ids = c["runs"]
        require(ids and all(type(i) is int and 0 <= i < 5 for i in ids), "candidate runs")
        for j in ids:
            require(linked[j] is None, "two candidates for one run")
            linked[j] = index
        require(sum(labels[j] for j in ids) / len(ids) == c["ok_mean"], "candidate test disagree")
        if c["patch"].endswith("... [patch truncated]"):
            clipped.append(index)
    picks = {}
    for name, look in judges.items():
        item = look.get(q["id"], {})
        picks[name] = [
            convert_pick(item.get("pick"), order, name.endswith(".perm")),
            amount(item.get("cost_usd")),
        ]
    return {
        "runs": [
            [idx, ok, amount(r["cost_usd"]), int(r["total_tokens"]), amount(r["wall_time_s"])]
            for idx, ok, r in zip(linked, labels, charges, strict=True)
        ],
        "clipped": sorted(clipped),
        "judges": picks,
        "heuristics": {n: float(control[n]) for n in HEURISTICS},
    }


def grade(root, panel):
    plan, _ = frozen(panel)
    folder = root if panel == PANELS[0] else root / "other"

    def read(name):
        return rows(folder, panel, name)

    groups = table(read(panel + ".items.jsonl.gz"), lambda r: r["id"])
    judges = {
        name: table(read(panel + "." + name + ".jsonl"), lambda r: r["id"]) for name in JUDGES
    }
    require(all(set(j) <= set(groups) for j in judges.values()), "unmatched judge rows")
    controls = table(read("selector_gains.csv.gz"), lambda r: r["config"] + "|" + r["instance_id"])
    picked = Counter(q["config"] for q in groups.values())
    fragile = Counter(r["config"] for r in controls.values() if 0 < int(r["n_ok"]) < 5)
    runs = table(
        [
            r
            for r in read("runs.csv.gz")
            if r["attempt"] == "canonical"
            and r["agent_config_id"] + "|" + r["instance_id"] in groups
        ],
        lambda r: (r["agent_config_id"] + "|" + r["instance_id"], int(r["run_index"])),
    )
    require(5 * len(plan) == len(runs) and set(map(sha, groups)) == set(plan), "coverage")
    results = {}
    for name, q in groups.items():
        require(
            q["config"] + "|" + q["instance_id"] == name
            and q["n_groups"] == len(controls)
            and q["n_flaky_groups"] == sum(fragile.values()),
            "population",
        )
        key = sha(name)
        entry = account(q, plan[key], [runs[name, j] for j in range(5)], controls[name], judges)
        entry["weight"] = [fragile[q["config"]], picked[q["config"]]]
        results[key] = entry
    return {
        "selection": FROZEN[panel],
        "population": len(controls),
        "flaky": sum(fragile.values()),
        "represented": sum(fragile[k] for k in picked),
        "gap_fifths": sum(5 - int(r["n_ok"]) for r in controls.values() if int(r["n_ok"])),
        "rows": results,
    }


def run(root, target):
    target.mkdir(parents=True, exist_ok=True)
    for panel in PANELS:
        result = grade(root, panel)
        path = target / ("variance-grades-" + panel + ".json.gz")
        if not path.exists():
            write(path, result)
        require(read_gz(path) == result, "published records changed")
        print(panel, sha(result), len(result["rows"]), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("target", type=Path)
    args = p.parse_args()
    run(args.root, args.target)
