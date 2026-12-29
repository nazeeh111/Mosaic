"""Verify program rosters and recompute medians across the six timing orders."""

from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
from statistics import median

from .evidence import require
from .verify_alignment import duration
from .verify_fresh import RESULTS, read_gz
from .verify_isolation import LIVE

ARMS = ("parent", "memo", "candidate")
PINS = {
    "parent": "bef5284c5bbefbf60e44572487772642cda07bfe98df9c13e72dd1046253ad27",
    "candidate": "351d21988fc240c048329f90e8fd0e0429e0ad8f1472c5465bd76ad133554d82",
}
RESULT = RESULTS / "planning.json.gz"


def report(data):
    runs = data["trials"]
    live = read_gz(LIVE)
    cohorts = {}
    for f in ("production", "transfer"):
        for row in map(json.loads, (RESULTS / (f + ".jsonl")).read_bytes().splitlines()):
            case = row["instance"].split("-")[-1]
            versions = [r["tree"] for _, r in sorted(row["pool"].items()) if "tree" in r]
            cohorts[case] = (row["base"], list(dict.fromkeys(versions)))
    require(len(cohorts) == 14 and data["versions"] == PINS, "different implementation or corpus")
    require(
        runs.keys() == cohorts.keys() | {"shared", "batch"}
        and data["live"] == {k: live["results"][k] for k in ("shared", "batch")},
        "different traces",
    )
    for case, result in runs.items():
        base, inputs = cohorts.get(
            case, (live["pin"]["base"], list(dict.fromkeys(t for _, t in live["pin"]["roster"])))
        )
        require(
            result["inputs"] == inputs and result["base"] == base and len(result["identity"]) == 64,
            "different input programs: " + case,
        )
        require(
            [tuple(x["order"]) for x in result["trials"]] == list(itertools.permutations(ARMS)),
            "different run order",
        )
        for trial in [result["warmup"], *result["trials"]]:
            require(trial["times"].keys() == set(ARMS), "missing comparison")
            for times in trial["times"].values():
                require(
                    times.keys() == ({"build", "plan"} if case in data["live"] else {"build"}),
                    "unexpected stage",
                )
                for field in ("cpu", "seconds"):
                    a = times["build"][field]
                    b = times.get("plan", times["build"])[field]
                    require(duration(a) and duration(b) and b >= a > 0, "bad timing")
    require(runs["shared"]["identity"] == runs["batch"]["identity"], "different edit spaces")

    def summarize(group, stage):
        values = {}
        for unit in ("cpu", "seconds"):
            totals = {
                a: median(
                    sum(runs[k]["trials"][i]["times"][a][stage][unit] for k in group)
                    for i in range(6)
                )
                for a in ARMS
            }
            values[unit] = {
                **totals,
                "parent_ratio": totals["parent"] / totals["candidate"],
                "memo_ratio": totals["memo"] / totals["candidate"],
            }
        return values

    return {
        "historical": summarize(cohorts, "build"),
        "inputs": sum(len(v[1]) for v in cohorts.values()),
        "build": {c: summarize([c], "build") for c in runs},
        "plan": {c: summarize([c], "plan") for c in data["live"]},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--file", type=Path, default=RESULT)
    print(json.dumps(report(read_gz(p.parse_args().file)), indent=2))
