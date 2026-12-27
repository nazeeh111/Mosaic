"""Replay Java, Ruby and PHP archives under the frozen local fixtures."""

from __future__ import annotations

import argparse
import json
import re
import resource
import subprocess
import tempfile
import time
from pathlib import Path

from mosaic.adapters import _mini
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.workspace import digest

from . import php_runtime
from .languages import CASES, FIXTURES, GSON, ROOT, compile_gson
from .languages import trial as language_trial
from .multilingual import LOCK, PUBLIC
from .sources import apply, source
from .study import atomic, patch

METHODS = (
    "terminal",
    "snapshots",
    "adaptive",
    "paired",
    "additive",
    "consensus",
    "greedy",
    "random",
)
SEED = 378
BUDGET = 12
HISTORY = FIXTURES.with_name("results") / "multilingual.json"


def load(case):
    pin = json.loads(LOCK.read_bytes())
    entry = pin["inputs"][case]
    (path,) = entry["files"]
    original = source(
        f"{PUBLIC}/{entry['repo']}/{entry['base']}/{path}",
        entry["files"][path],
        ROOT / "files" / case / path,
    )
    base = {path: original.decode()}
    rel = entry["trajectory"]
    trace = source(
        f"{PUBLIC}/SWE-bench/{pin['model']}/{pin['archive']}/{rel}",
        entry["sha256"],
        ROOT / rel,
    )
    events, _ = _mini(json.loads(trace), base)
    submissions = {}
    for label, text in events:
        try:
            tree = apply(base, text)
        except ValueError:
            continue
        submissions[label] = tree
    expected = json.loads(HISTORY.read_bytes())["cases"][case]
    states = {digest(tree): tree for tree in submissions.values()}
    if (
        sorted(states) != expected["states"]
        or digest(submissions["terminal"]) != expected["terminal"]
    ):
        raise ValueError("snapshot mismatch")
    rel = f"tasks/{case}/gold.patch"
    reference = source(
        f"{PUBLIC}/SWE-bench/swe-bench-multilingual-tasks/{pin['task_repo']}/{rel}",
        pin["reference"][case],
        ROOT / rel,
    )
    # Only the changed implementation belongs in the comparison fixture.
    parts = [
        d
        for d in re.split(r"(?=^diff --git )", reference.decode(), flags=re.MULTILINE)
        if d.startswith(f"diff --git a/{path} b/{path}\n")
    ]
    positive = apply(base, parts[0]) if len(parts) == 1 else None
    return base, states, positive, expected


def trial(case, data, mode, classes):
    if case in php_runtime.CASES:
        return php_runtime.trial(case, data, mode, classes)
    return language_trial(case, data, mode, classes)


def measured(case, tree, mode, classes, out):
    key = digest(tree)
    path = out / f"{mode}-{key}.json"
    if path.exists():
        data = json.loads(path.read_bytes())
        if data["tree"] != key or data["mode"] != mode:
            raise ValueError("changed observation")
        return data

    def usage():
        r = resource.getrusage(resource.RUSAGE_CHILDREN)
        return r.ru_utime + r.ru_stime

    before = usage()
    start = time.perf_counter()
    try:
        data = trial(
            case, next(iter(tree.values())).encode(), mode.removeprefix("repeat-"), classes
        )
    except (subprocess.TimeoutExpired, ValueError) as exc:
        data = {"status": "unknown", "wall": time.perf_counter() - start, "error": str(exc)[:900]}
    data.update(tree=key, mode=mode, cpu=usage() - before)
    atomic(path, data)
    return data


def costs(records):
    return {
        "queries": len(records),
        "wall_s": sum(o["wall"] for o in records),
        "child_cpu_s": sum(o["cpu"] for o in records),
    }


def run(case, out, classes, build_s):
    start = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    php = case in php_runtime.CASES
    pin = {
        "case": case,
        "inputs": digest(LOCK.read_bytes()),
        "sources": {
            p.name: digest(p.read_bytes())
            for p in [
                Path(__file__),
                FIXTURES.with_name("languages.py"),
                *sorted(FIXTURES.glob("*.*")),
                *sorted((FIXTURES.parents[1] / "mosaic").glob("*.py")),
            ]
        },
    }
    if php:
        for path in [Path(php_runtime.__file__), php_runtime.LOCK]:
            pin["sources"][path.name] = digest(path.read_bytes())
        pin["runner"] = digest(classes[0][0].read_bytes())
    if (out / "pin.json").exists() and pin != json.loads((out / "pin.json").read_bytes()):
        raise ValueError("changed experiment")
    atomic(out / "pin.json", pin)
    base, trees, positive, episode = load(case)
    info = {
        "case": case,
        "identity": digest(pin),
        "base": digest(base),
        "states": list(trees),
        "terminal": episode["terminal"],
        "calls": episode["calls"],
        "reported_usd": episode["reported_usd"],
        "trace_span_s": episode["observed_span_s"],
        "build_support_s": build_s,
        "recovery_model_calls": 0,
    }
    if positive is None:
        return {**info, "status": "reference_outside_fixture"}
    public, private = {}, {}
    names = php_runtime.CASES[case][0] if php else CASES[case]
    target = (1 << len(names)) - 1

    def probe(tree, role=None):
        key = digest(tree)
        if key not in public:
            row = measured(case, tree, "probe", classes, out)
            if row["status"] == "unknown":
                raise ValueError(f"indeterminate probe {key}")
            public[key] = row
        return {"passed": sum(1 << i for i, v in enumerate(public[key]["values"]) if v)}

    if php:
        info.update(runner=pin["runner"], reference_support="all upstream PHP changes")
    ref_mode = "ref-" if case == php_runtime.CARBON else ""
    reference = measured(case, positive, ref_mode + "gate", classes, out)
    if reference["status"] != "ok" or (
        php and any(isinstance(v, dict) for v in reference["values"])
    ):
        return {**info, "status": "unusable_reference"}

    def grade(tree):
        key = digest(tree)
        if key not in private:
            row = measured(case, tree, "gate", classes, out)
            if row["status"] == "unknown":
                raise ValueError(f"indeterminate comparison {key}")
            row["passed"] = row["status"] == "ok" and row["values"] == reference["values"]
            private[key] = row
        return private[key]["passed"]

    base_mask = probe(base)["passed"]
    if ref_mode:
        ref_public = measured(case, positive, ref_mode + "probe", classes, out)
        reference_mask = sum(1 << i for i, v in enumerate(ref_public["values"]) if v)
    else:
        reference_mask = probe(positive)["passed"]
    if php:
        reference_repeat = measured(
            case, positive, "ref-gate" if not ref_mode else "repeat-ref-gate", classes, out
        )
        ref_ok = (
            reference_repeat["status"] == "ok" and reference_repeat["values"] == reference["values"]
        )
    else:
        ref_ok = grade(positive)
    control = [base_mask, reference_mask, grade(base), ref_ok]
    info.update(control=control, reference=digest(positive), observations=len(reference["values"]))
    if control[0] == target or control[1] != target or control[2:] != [False, True]:
        return {**info, "status": "uncalibrated"}
    print(case, "calibrated", control, flush=True)
    methods = {}
    proposals = {}
    for method in METHODS + (("evolve",) if php else ()):
        items = [trees[episode["terminal"]]] if method == "terminal" else list(trees.values())
        elapsed = 0.0

        def check(tree, role):
            nonlocal elapsed
            started = time.perf_counter()
            result = probe(tree)
            elapsed += time.perf_counter() - started
            return result

        began = time.perf_counter()
        space = Space(base, items)
        selection = method in {"terminal", "snapshots"}
        result = solve(
            space,
            names,
            check,
            budget=0 if selection else BUDGET,
            reduce=True,
            seed=SEED,
            method="adaptive" if selection else method,
        )
        planning = time.perf_counter() - began - elapsed
        key = None
        if result["winner"] is not None:
            tree = space.render(result["winner"])
            key = digest(tree)
            proposals[key] = tree
        trace = [r["tree"] for r in result["trace"]]
        methods[method] = {
            "answer": key,
            "trace": trace,
            "status": result["status"],
            "attempts": result["attempts"],
            "probe": costs([public[k] for k in trace]),
            "planner_s": planning,
        }
    if (out / "sealed.json").exists():
        previous = json.loads((out / "sealed.json").read_bytes())
        for method, row in methods.items():
            row["planner_s"] = previous[method]["planner_s"]
        if previous != methods:
            raise ValueError("sealed decisions changed")
    atomic(out / "sealed.json", methods)
    print(case, "sealed", len(proposals), "nominations", flush=True)
    for tree in trees.values():
        grade(tree)
    repeats = {}
    for key, tree in proposals.items():
        delta = patch(base, tree)
        fresh = apply(base, delta.decode())
        if fresh != tree:
            raise ValueError("Git replay changed nomination")
        if grade(fresh):
            second = trial(case, next(iter(fresh.values())).encode(), "gate", classes)
            if second["status"] != "ok" or second["values"] != reference["values"]:
                raise ValueError("confirmation unstable")
            repeats[key] = second["wall"]
            (out / (key + ".patch")).write_bytes(delta)
    for name, item in methods.items():
        key = item["answer"]
        seen = {digest(base), episode["terminal"]} if name == "terminal" else {digest(base), *trees}
        if key:
            seen.add(key)
        item["gate"] = costs([private[k] for k in seen])
        item["confirmation_s"] = repeats.get(key, 0)
        item["accepted"] = key in repeats
        item["kind"] = (
            "miss"
            if not key
            else "rejected"
            if key not in repeats
            else "terminal"
            if key == episode["terminal"]
            else "earlier"
            if key in trees
            else "new"
            if not any(private[k]["passed"] for k in trees)
            else "alternative"
        )

    # Extra queries only characterize reachability after all choices are fixed.
    masks, complete = space.universe()
    if not complete:
        raise ValueError("unbounded case")
    universe = {}
    unknown = []
    for mask in masks:
        tree = space.render(mask)
        key = digest(tree)
        if key in universe:
            continue
        try:
            passed = probe(tree)["passed"]
            gate = grade(tree) if not php or passed == target or key in private else None
            universe[key] = {"public": passed, "gate": gate}
        except ValueError:
            if not php or not any(
                json.loads(p.read_bytes()).get("status") == "unknown"
                for p in out.glob(f"*-{key}.json")
            ):
                raise
            unknown.append(key)
            universe[key] = {"public": None, "gate": None}
        if php and len(universe) % 50 == 0:
            print(case, "enumerated", len(universe), flush=True)
    print(case, "reachable", len(universe), "accepted", len(repeats), flush=True)
    return {
        **info,
        "status": "scored",
        "methods": methods,
        "target": target,
        "universe": universe,
        "unknown": unknown,
        "extra_stdout": sorted(k for k, r in public.items() if r.get("stdout_bytes")),
        "reference_cost": costs(
            [reference, ref_public if ref_mode else public[digest(positive)]]
            + ([reference_repeat] if php else [])
        ),
        "unknown_cost": costs(
            [
                json.loads(p.read_bytes())
                for key in unknown
                for p in out.glob(f"*-{key}.json")
                if json.loads(p.read_bytes()).get("status") == "unknown"
            ]
        ),
        "total_probe": costs(list(public.values())),
        "total_gate": costs(list(private.values())),
        "episode_s": time.perf_counter() - start,
        "build_rejections": sum(r["status"] == "build" for r in public.values()),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["fetch", "run", "evidence"])
    p.add_argument("cases", nargs="*")
    p.add_argument("--root", type=Path)
    p.add_argument(
        "--php", action="store_true", help="use only PHP cases and their comparison procedure"
    )
    args = p.parse_args()
    population = php_runtime.CASES if args.php else CASES
    args.root = args.root or ROOT / ("php" if args.php else "execution")
    cases = args.cases or list(population)
    if len(cases) != len(set(cases)) or not set(cases) <= population.keys():
        p.error("expected unique case IDs")
    if args.stage == "evidence":
        rows = [json.loads((args.root / c / "report.json").read_bytes()) for c in cases]
        atomic(args.root / "comparison.json", rows)
        return
    for case in cases:
        if args.stage == "fetch":
            load(case)
            if args.php:
                php_runtime.fetch(case)
            continue
        out = args.root / case
        if (out / "report.json").exists():
            print(case, "already complete, check stored report", flush=True)
            continue
        with tempfile.TemporaryDirectory(prefix="mosaic-cross-") as tmp:
            before = time.perf_counter()
            if args.php:
                load(case)
                classes = php_runtime.prepare(case, Path(tmp))
            else:
                classes = compile_gson(Path(tmp)) if case == GSON else None
            build_s = time.perf_counter() - before if classes else 0
            result = run(case, out, classes, build_s)
            atomic(out / "report.json", result)
            print(case, result["status"], flush=True)


if __name__ == "__main__":
    main()
