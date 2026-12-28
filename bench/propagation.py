"""Regrade earlier failures with a frozen voter and a matched edit-space ablation."""

from __future__ import annotations

import argparse
import ast
import json
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.propagation import proposals
from mosaic.workspace import digest

from .evidence import read
from .expand import CAP, SEED, identity, pin
from .native import HERE, calibrate, checkout
from .probes import NAMES
from .sources import (
    DATA,
    EXPANSION,
    HISTORICAL,
    TRANSFER,
    build_pool,
    candidates,
    manifest,
    prepare,
)
from .study import Measurements, atomic

FOCUS = ("15103", "15809")
METHODS = ("adaptive", "whole", "paired", "consensus", "evolve")


def screen(*, scoped=False):
    """Apply the proposer to the archived input outcomes. Execute no candidate."""
    result = {}
    for cohort, cases in (
        ("production", HISTORICAL),
        ("transfer", TRANSFER),
        ("expansion", EXPANSION),
    ):
        lock = manifest(expanded=cohort == "expansion")
        pools = candidates(lock, cases)
        for line in (HERE / "results" / (cohort + ".jsonl")).read_bytes().splitlines():
            record = json.loads(line)
            row = record.get("expanded", record)
            if "instance" not in row:
                continue
            case = row["instance"].split("-")[-1]
            prepare(lock, case)
            with checkout(case, tests=False) as root:
                base, pool = build_pool(case, root, pools[case])
            inputs = {digest(v): v for v in pool.values()}
            observed = {v["tree"]: v["bits"] for v in row["probes"]}
            original = {item["tree"] for item in record["pool"].values() if "tree" in item}
            if set(inputs) != original or digest(base) != row["base"]:
                raise ValueError("wrong archived sources")
            space = Space(base, list(inputs.values()), propagate=True, scoped=scoped)
            rows = {0: observed[row["base"]]}
            rows.update((m, observed[key]) for m, key in zip(space.originals, inputs, strict=True))
            target = (1 << len(NAMES[case])) - 1
            choices = (
                list(proposals(space, rows, {}, target)) if target not in rows.values() else []
            )
            result[case] = {
                "inputs": len(inputs),
                "sites": len(space.propagated),
                "candidates": len(choices),
                "first": digest(space.render(choices[0][0])) if choices else None,
            }
            print(case, result[case], flush=True)
    if len(result) != 20:
        raise ValueError("incomplete screen")
    return result


def deletion(base, space):
    (site,) = [site for site in space.propagated.values() if site["kind"] == "guard"]
    name = site["path"]
    source = base[name]
    (node,) = [
        n
        for n in ast.walk(ast.parse(source))
        if isinstance(n, ast.If) and n.body[0].lineno == site["to"]
    ]
    lines = source.splitlines(keepends=True)
    return {**base, name: "".join(lines[: node.lineno - 1] + lines[node.end_lineno :])}


def run(case, out):
    out.mkdir(parents=True, exist_ok=True)
    lock = manifest(expanded=True)
    prepare(lock, case)
    version = identity(case, lock["submissions"], list(METHODS))
    version["driver"] = digest(Path(__file__).read_bytes())
    pin(out / "identity.json", version)
    if (out / "score.json").exists():
        raise ValueError("already scored, verify or choose a new output directory")
    start = time.monotonic()
    control = out / "calibration.json"
    if not control.exists():
        atomic(control, calibrate(case))
    calibration = read(control)
    if not calibration["eligible"]:
        raise ValueError("calibration failed")
    pool = candidates(lock, [case])[case]
    measures = Measurements(case, out)
    methods = []
    with checkout(case, tests=False) as root:
        measures.base, inputs = build_pool(case, root, pool)
        pin(out / "pool.json", pool)
        if digest(measures.base) != calibration["base"] or not inputs:
            raise ValueError("input mismatch")
        for extended in (True, False):
            for arm in METHODS:
                cpu = time.process_time()
                result = measures.search(
                    root, inputs, arm, CAP, SEED, reduce=True, propagate=extended
                )
                result["planner_cpu"] = time.process_time() - cpu
                result["expanded"] = extended
                methods.append(result)
                print(
                    case,
                    arm,
                    extended,
                    result["status"],
                    result["first_hit"],
                    result["attempts"],
                    flush=True,
                )
        if case == "15809":
            space = Space(measures.base, list(inputs.values()), propagate=True)
            tree = deletion(measures.base, space)
            query = measures.observe(root, tree, "probe")
            passed = query["bits"] == (1 << len(NAMES[case])) - 1
            # This one-site diagnostic uses the location supplied by the guard rule.
            methods.append(
                {
                    "method": "delete",
                    "expanded": True,
                    "solution": digest(tree) if passed else None,
                    "status": "recovered" if passed else "miss",
                    "trace": [{"tree": digest(tree), "role": "search", "passed": query["bits"]}],
                    "attempts": 1,
                    "first_hit": 1 if passed else None,
                    "seconds": query["seconds"],
                    "cpu": query["cpu"],
                    "planner_cpu": None,
                }
            )
        sealed = out / "sealed.json"
        if sealed.exists():
            for current, old in zip(methods, read(sealed), strict=True):
                for field in ("planner_seconds", "seconds", "planner_cpu"):
                    if field in current:
                        current[field] = old[field]
        pin(sealed, methods)
    all_failed = measures.audit(inputs, methods)
    atomic(
        out / "score.json",
        {
            "case": case,
            "version": digest(version),
            "base": digest(measures.base),
            "all_failed": all_failed,
            "probes": measures.probes,
            "gates": measures.tests,
            "methods": methods,
            "elapsed": time.monotonic() - start,
        },
    )
    print(
        case,
        "complete",
        all_failed,
        [(r["method"], r["expanded"]) for r in methods if r["accepted"]],
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["screen", *FOCUS])
    parser.add_argument("--out", type=Path, default=DATA / "propagation")
    args = parser.parse_args()
    if args.stage == "screen":
        args.out.mkdir(parents=True, exist_ok=True)
        pin(args.out / "screen.json", screen())
    else:
        run(args.stage, args.out / args.stage)
