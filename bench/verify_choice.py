"""Verify the chain of controls, rejections, nominations and fresh comparisons."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .evidence import read, require, sha
from .verify_collective import accounting, load
from .verify_fresh import RESULTS


def verify(plan, grade):
    limits = plan.get("limits", False)
    full = 511 if limits else 255
    label = "extended" if limits else "fresh"
    first = read(RESULTS / "offset-decimal-public.json")
    single = plan.get("single", False)
    parent = first["witness"] if single else sha(first)
    require(parent == plan["input"] and sha(plan) == grade["public"], "different nomination")
    (second,) = {m["trials"][-1]["tree"] for m in first["methods"].values()}
    controls = [["base", first["base"], 60], ["input", first["witness"], 191]]
    if not single:
        controls.append(["input", second, 127])
    require(plan["trees"] == [q[1] for q in controls[1:]] and plan["legacy"] == 0, "wrong pool")
    ordinary, joined = (plan["methods"][name] for name in ("ordinary", "compose"))
    require(
        ordinary["status"] == "exhausted"
        and ordinary["candidate"] is None
        and joined["status"] == "recovered"
        and joined["choice"]["kind"] == ("limit" if limits else "choice")
        and (
            joined["choice"]["operation"] == "max"
            if limits
            else joined["choice"]["condition"] == "not decimal_pos"
        ),
        "wrong search",
    )
    accounting(plan["total"], [ordinary["time"], joined["time"]])
    for r in (ordinary, joined):
        trace = r["trace"]
        require(
            trace[: len(controls)] == controls
            and r["trials"] == len(trace) - len(controls) <= 8
            and all(row[0] == "search" for row in trace[len(controls) :])
            and len({row[1] for row in trace}) == len(trace)
            and r["model_calls"] == 0
            and r["processes"] == (3 if limits else 2) * (len(trace) + 2),
            "different public controls or charges",
        )
        passes = [h for _, h, outcome in trace if outcome == full]
        if r["candidate"]:
            require(
                passes == [trace[-1][1]] == [r["candidate"]] and r["confirmations"] == [full, full],
                "unconfirmed repair",
            )
        else:
            require(
                not passes and r["confirmations"] == [191 if single else 127] * 2, "incorrect miss"
            )
    if single:
        wide = read(RESULTS / "limit-decimal-public.json")
        steps = joined["decisions"]
        failed = joined["trace"][7]
        require(
            limits
            and joined["candidate"] == wide["methods"]["compose"]["candidate"]
            and len(steps) == joined["trials"] == 8
            and all(s["offset"] is True for s in steps[:6])
            and failed == ["search", second, 127]
            and all(
                s["trial"] == steps[5]["edit"]
                and s["gained"] == (127 & ~191)
                and s["joint"] == (127 | 191)
                for s in steps[6:]
            ),
            "wrong intervention history",
        )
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
    if single:
        require(set(gate["contributors"]["by_run"]) == {"first-repair"}, "incorrect attribution")
    for row, ok in zip(outcomes, [False] * len(controls) + [True, True], strict=True):
        require(
            row["error"] is None and row["passed"] is ok and row["checks"] == {label: ok},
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
    counts = [3744, 13872, 2448, 8192]
    if limits:
        datasets.append(result["extended"])
        counts.append(12096)
    require(
        [r["checks"] for r in datasets] == counts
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


def candidates(directory, limits=False):
    """Optional source-only inspection. No archive submission is executed."""
    from mosaic.edits import Space

    from .collective import base, unit
    from .offset_study import panel, replay
    from .verify_offsets import PUBLIC

    rows = load(PUBLIC)["rows"]
    kind = "limit" if limits else "choice"
    for k, case, info in panel(directory):
        programs = {}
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
                base(case),
                [unit(sources[i]) for i in keys],
                compose=True,
                composition_version=4 if limits else 3,
            )
            programs[group] = {}
            for bit, entry in space.compositions.items():
                if entry["kind"] == kind:
                    tree = space.render(bit)
                    programs[group].setdefault(sha(tree), tree)
        yield k, case, programs


def exposure(directory, limits=False):
    counts = {"tasks": 0, "original": 0, "expanded": 0}
    for _, _, programs in candidates(directory, limits):
        counts["tasks"] += 1
        for group, programs_ in programs.items():
            counts[group] += bool(programs_)
    return counts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exposure", type=Path)
    cli.add_argument("--limits", action="store_true", help="count local min and max opportunities")
    cli.add_argument(
        "--single", action="store_true", help="check the replay from just the original witness"
    )
    opts = cli.parse_args()
    prefix = "single" if opts.single else "limit" if opts.limits else "choice"
    plan = read(RESULTS / f"{prefix}-decimal-public.json")
    grade = read(RESULTS / f"{prefix}-decimal-grade.json")
    pin = (
        "56463afb319d1a172f6509e7fbdb167950d673e0750a7bc5d7ead479519c5a0d"
        if opts.limits
        else "9d61ef48aefddb6735bee16ef605eacce13bac286ffde0c7b484c0fe2b8633e9"
    )
    if opts.single:
        pin = "e2950fe5422e4e448569150a6e4f6b83f20f9604cce713dd31187895ce6a89ff"
    require(
        sha(grade) == pin
        and plan.get("limits", False) == (opts.limits or opts.single)
        and plan.get("single", False) is opts.single,
        "grade digest",
    )
    print(json.dumps(verify(plan, grade), indent=2))
    if opts.exposure:
        print(json.dumps(exposure(opts.exposure, opts.limits), indent=2))
