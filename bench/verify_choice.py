"""Verify the chain of controls, rejections, nominations and fresh comparisons."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .evidence import read, require, sha
from .verify_collective import accounting, load
from .verify_fresh import RESULTS


def verify(plan, grade):
    first = read(RESULTS / "offset-decimal-public.json")
    require(sha(first) == plan["input"] and sha(plan) == grade["public"], "different nomination")
    (second,) = {m["trials"][-1]["tree"] for m in first["methods"].values()}
    require(
        plan["trees"] == [first["witness"], second]
        and len(set(plan["trees"])) == 2
        and plan["legacy"] == 0,
        "wrong pair",
    )
    ordinary, joined = (plan["methods"][name] for name in ("ordinary", "compose"))
    require(
        ordinary["status"] == "exhausted"
        and ordinary["candidate"] is None
        and joined["status"] == "recovered"
        and joined["choice"]["kind"] == "choice"
        and joined["choice"]["condition"] == "not decimal_pos",
        "wrong search",
    )
    accounting(plan["total"], [ordinary["time"], joined["time"]])
    for r in (ordinary, joined):
        trace = r["trace"]
        require(
            trace[:3]
            == [
                ["base", first["base"], 60],
                ["input", plan["trees"][0], 191],
                ["input", second, 127],
            ]
            and r["trials"] == len(trace) - 3 <= 8
            and all(row[0] == "search" for row in trace[3:])
            and len({row[1] for row in trace}) == len(trace)
            and r["model_calls"] == 0
            and r["processes"] == 2 * (len(trace) + 2),
            "different public controls or charges",
        )
        passes = [h for _, h, outcome in trace if outcome == 255]
        if r["candidate"]:
            require(
                passes == [trace[-1][1]] == [r["candidate"]] and r["confirmations"] == [255, 255],
                "unconfirmed repair",
            )
        else:
            require(not passes and r["confirmations"] == [127, 127], "incorrect miss")
    result = grade["methods"]["compose"]
    gate = result["gate"]
    require(
        gate["report"][:20] == joined["report"]
        and gate["base"]["tree"] == first["base"]
        and sorted(e["tree"] for e in gate["inputs"]) == sorted(plan["trees"])
        and [e["tree"] for e in gate["confirmations"]] == [joined["candidate"]] * 2
        and gate["status"] == "passed"
        and gate["new_over_failed_pool"],
        "gate identity",
    )
    outcomes = [gate["base"], *gate["inputs"], *gate["confirmations"]]
    for row, ok in zip(outcomes, [False, False, False, True, True], strict=True):
        require(
            row["error"] is None and row["passed"] is ok and row["checks"] == {"fresh": ok},
            "incorrect gate outcome",
        )
    require(
        len(result["upstream"]) == 2
        and all(
            r["executed"] == 6
            and r["passed"]
            and not any(r[k] for k in ("failed", "errors", "skipped"))
            for r in result["upstream"]
        ),
        "upstream checks",
    )
    datasets = [
        result["previous"],
        result["boundary"]["ordinary"],
        result["boundary"]["precise"],
        result["fresh"],
    ]
    require(
        [r["checks"] for r in datasets] == [3744, 13872, 2448, 8192]
        and all(r["divergent"] == 0 and not r["example"] for r in datasets),
        "differential checks",
    )
    return {
        "inputs": plan["trees"],
        "accepted": joined["candidate"],
        "calls_in_prior_grids": sum(d["checks"] for d in datasets[:-1]),
        "calls_in_fresh_sample": datasets[-1]["checks"],
        "upstream_per_repeat": 6,
        "trials": {"ordinary": ordinary["trials"], "compose": joined["trials"]},
        "public": plan["total"],
        "grade": grade["total"],
    }


def exposure(directory):
    """Optional source-only inspection. No archive submission is executed."""
    from mosaic.edits import Space

    from .collective import base, unit
    from .offset_study import panel, replay
    from .verify_offsets import PUBLIC

    rows = load(PUBLIC)["rows"]
    counts = {"tasks": 0, "original": 0, "expanded": 0}
    for k, case, info in panel(directory):
        counts["tasks"] += 1
        plan = rows[k]["plan"]
        sources = replay(case, info, plan)
        pool = info["pools"][0]["members"]
        extra = [
            t[0]
            for policy in plan["policies"].values()
            for t in policy["trials"]
            if plan["outcomes"][t[0]][0] != 2 ** info["width"] - 1
        ]
        for group, keys in (("original", pool), ("expanded", list(dict.fromkeys(pool + extra)))):
            space = Space(
                base(case), [unit(sources[i]) for i in keys], compose=True, composition_version=3
            )
            counts[group] += any(entry["kind"] == "choice" for entry in space.compositions.values())
    return counts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exposure", type=Path)
    opts = cli.parse_args()
    plan = read(RESULTS / "choice-decimal-public.json")
    grade = read(RESULTS / "choice-decimal-grade.json")
    require(
        sha(grade) == "9d61ef48aefddb6735bee16ef605eacce13bac286ffde0c7b484c0fe2b8633e9",
        "grade digest",
    )
    print(json.dumps(verify(plan, grade), indent=2))
    if opts.exposure:
        print(json.dumps(exposure(opts.exposure), indent=2))
