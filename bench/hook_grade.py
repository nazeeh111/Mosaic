"""Grade both single-donor moves and compare observed behavior in fresh interpreters."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from .alignment_gate import DIFFS, charge, environment, reference
from .alignment_pool import DATA, ROOT, TASKS, TRIALS, load
from .alignment_study import costs
from .evidence import read, require, sha
from .fresh_search import run_candidate
from .native import python
from .rebuild_hooks import CASE, baselines
from .sources import prepare
from .study import atomic
from .verify_alignment_gate import OUTPUT, read_gz, verdict
from .verify_fresh import RESULTS


def observe(root, case, script):
    independent = script == "independent"
    args = [case if independent else "override", str(TRIALS / "deps")]
    cmd = [python(case), "-IB", str(ROOT / "fixtures" / (script + ".py")), *args]
    start, cpu = time.monotonic(), costs()
    env = {"HOME": str(root), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "TZ": "UTC"}
    try:
        child = subprocess.run(
            cmd, cwd=root, capture_output=True, env=env, timeout=300, check=False
        )
    except subprocess.TimeoutExpired:
        row = {"error": "timeout"}
    else:
        row = {"exit": child.returncode, "log": sha([sha(child.stdout), sha(child.stderr)])}
        if independent and not child.returncode:
            try:
                row["scenarios"] = json.loads(child.stdout)["scenarios"]
            except (ValueError, KeyError, TypeError):
                row["error"] = "invalid observations"
        elif not independent and child.returncode in (0, 1):
            row["checks"] = {"override": not child.returncode}
        else:
            row["error"] = "driver failed"
    return {**row, "cpu": costs() - cpu, "seconds": time.monotonic() - start}


def measure(case, root, plan, base, tree, stage):
    if stage in ("public", "upstream"):
        return charge(root, case, plan, base, tree, public=stage == "public")
    start, cpu = time.monotonic(), costs()
    row = run_candidate(root, base, tree, lambda: observe(root, case, stage))
    return {**row, "elapsed": time.monotonic() - start, "child_cpu": costs() - cpu}


def controls(case):
    meta = {**TASKS[case], "diff": DIFFS[case], "repo": "django/django"}
    prepare({"tasks": {case: meta}}, case)
    public = read_gz(RESULTS / "alignment-public.json.gz")[case]
    grade = read_gz(OUTPUT)["cases"][case]
    pool, base, inputs = load(case)
    require(public["identity"]["pool"] == pool, "different submissions")
    return grade, pool, base, inputs


def trial(folder, repeat):
    grade, pool, base, inputs = controls(CASE)
    start, cpu = time.monotonic(), costs()
    trees, baseline = baselines(DATA, pool)
    folder.mkdir(parents=True, exist_ok=True)

    def record(name, value):
        path = folder / (name + ".json")
        if not path.exists():
            atomic(path, value)
        require(read(path) == value, "changed " + name)

    record("baselines", baseline)
    if not (folder / "rebuild.json").exists():
        record("rebuild", {"seconds": time.monotonic() - start, "cpu": costs() - cpu})
    drivers = ("hook_grade", "rebuild_hooks", "fixtures/independent", "fixtures/overriding")
    required = {
        **grade["identity"]["drivers"],
        **{n: sha((ROOT / (n + ".py")).read_bytes()) for n in drivers},
    }
    for name, key in required.items():
        require(sha((ROOT / (name + ".py")).read_bytes()) == key, "driver mismatch " + name)
    record("drivers", required)
    prefix = "repeat-" if repeat else ""
    with environment(CASE) as (root, plan, setup):
        require(plan == grade["identity"]["plan"], "different test methods")
        original, ref = reference(root, CASE, base)
        require(original == base and sha(ref) == grade["positive"]["tree"], "different control")
        if not (folder / (prefix + "setup.json")).exists():
            record(prefix + "setup", setup)
        programs = {**trees, "reference": ref}
        if not repeat:
            programs["base"] = base
            programs.update({f"worker-{i}": inputs[key] for i, key in enumerate(sorted(inputs))})
        for stage in ("upstream", "public", "overriding", "independent"):
            if repeat and stage in ("public", "overriding"):
                continue
            for name, tree in programs.items():
                if name not in trees and stage != "independent":
                    continue
                key = prefix + stage + "-" + name
                path = folder / (key + ".json")
                if not path.exists():
                    record(key, measure(CASE, root, plan, base, tree, stage))
                item = read(path)
                require(item["tree"] == sha(tree), "changed program")
                if stage == "upstream":
                    result = verdict(item, plan)
                elif "checks" in item:
                    result = all(item["checks"].values())
                else:
                    result = item.get("error", len(item.get("scenarios", {})))
                print(key, result, round(item["elapsed"], 2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeat", action="store_true")
    args = parser.parse_args()
    trial(args.out.resolve(), args.repeat)


if __name__ == "__main__":
    main()
