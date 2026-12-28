"""Execute historical Django tests against a previously sealed public study."""

from __future__ import annotations

import argparse
import re
import shutil
import time
from contextlib import contextmanager
from pathlib import Path

from .alignment_pool import DATA, ROOT, TASKS, TRIALS, load
from .alignment_study import costs, invoke
from .evidence import read, require, sha
from .fresh_gate import checkout, methods, upstream
from .fresh_search import run, run_candidate
from .native import apply_bytes
from .sources import prepare
from .study import atomic
from .verify_alignment import PUBLIC, read_gz, verify
from .verify_fresh import verify_grade

DIFFS = read(ROOT / "alignment-references.json")


@contextmanager
def environment(case):
    start, cpu = time.monotonic(), costs()
    with checkout(case) as root:
        # The upstream command tests replace PYTHONPATH with precisely
        # the checkout and its tests. Stage the same packages there.
        for name in ("pytz", "sqlparse", "asgiref"):
            shutil.copytree(
                TRIALS / "deps" / name, root / name, ignore=shutil.ignore_patterns("__pycache__")
            )
        plan = methods(case, root)
        yield root, plan, {"seconds": time.monotonic() - start, "cpu": costs() - cpu}


def reference(root, case, base):
    paths = [
        item["filename"]
        for item in read(DATA / "upstream" / (case + ".files"))
        if item["filename"].startswith("django/") and item["filename"].endswith(".py")
    ]
    original = {p: (root / p).read_bytes().decode() for p in paths}
    require(original.items() >= base.items(), "control scope")
    apply_bytes(root, upstream(case))
    tree = {p: (root / p).read_bytes().decode() for p in paths}
    for p, v in original.items():
        (root / p).write_bytes(v.encode())
    return original, tree


def charge(root, case, plan, base, tree, *, public=False):
    request = {**plan, "case": case, "dependencies": str(TRIALS / "deps")}

    def observe():
        return (
            invoke(case, root) if public else run(case, root, ROOT / "partial_driver.py", request)
        )

    start, cpu = time.monotonic(), costs()
    row = run_candidate(root, base, tree, observe)
    row.update(elapsed=time.monotonic() - start, child_cpu=costs() - cpu)
    if row.get("failed"):
        match = re.search(r"FAILED \(([^()]+)\)\s*$", row["tail"])
        if match:
            row["events"] = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", match[1])}
    return row


def grade(case, public, stage, out):
    t = TASKS[case]
    prepare({"tasks": {case: {**t, "diff": DIFFS[case], "repo": "django/django"}}}, case)
    pool, base, inputs = load(case)
    require(pool == public["identity"]["pool"], "different worker cohort")
    folder = out / case
    folder.mkdir(exist_ok=True, parents=True)
    nominations = {d["winner"] for d in public["public"]["methods"].values()} - {None}
    require(nominations <= inputs.keys(), "this sealed comparison nominated inputs only")
    with environment(case) as (root, plan, setup):
        programs = [("negative", base, base)]
        original, ref = reference(root, case, base)
        programs.extend([("positive", original, ref), ("public-reference", original, ref)])
        pin = {
            "case": case,
            "measurement": public["seal"],
            "plan": plan,
            "test_change": DIFFS[case],
            "control_paths": sorted(original),
            "drivers": {
                n: sha((ROOT / (n + ".py")).read_bytes())
                for n in (
                    "alignment_gate",
                    "alignment_study",
                    "fixtures/alignment",
                    "fresh_gate",
                    "partial_driver",
                    "partition_driver",
                    "fresh_search",
                )
            },
        }
        lock = folder / "identity.json"
        if not lock.exists():
            atomic(lock, pin)
        require(read(lock) == pin, "gate drift")
        runfile = folder / (stage + "-setup.json")
        if not runfile.exists():
            atomic(runfile, setup)
        print(case, len(plan["names"]), len(plan["targets"]), stage, flush=True)
        if stage == "grade":
            require(
                all((folder / (n + ".json")).exists() for n, _, _ in programs),
                "missing calibration",
            )
            programs = [(k, base, inputs[k]) for k in inputs]
        for name, start, tree in programs:
            p = folder / (name + ".json")
            if not p.exists():
                atomic(p, charge(root, case, plan, start, tree, public=name == "public-reference"))
            row = read(p)
            require(row["tree"] == sha(tree), "different tree")
            verdict = all(row["checks"].values()) if "checks" in row else verify_grade(row, plan)
            print(
                case,
                name[:16],
                verdict,
                row.get("error"),
                len(row.get("failed", [])),
                len(row.get("skipped", [])),
                round(row["elapsed"], 1),
                flush=True,
            )
    if stage == "grade":
        for key in sorted(nominations):
            destination = folder / ("repeat-" + key + ".json")
            if destination.exists():
                continue
            with environment(case) as (root, current, setup):
                require(current == plan, "mapping drift")
                row = charge(root, case, plan, base, inputs[key])
                row["checkout"] = setup
                atomic(destination, row)
                print(case, "repeat", key[:8], verify_grade(row, plan), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("controls", "grade"))
    p.add_argument("cases", nargs="*")
    p.add_argument("--out", type=Path, default=TRIALS / "gates")
    args = p.parse_args()
    data = read_gz(PUBLIC)
    verify(data)
    require(set(args.cases) <= TASKS.keys(), "unknown case")
    for case in args.cases or TASKS:
        grade(case, data[case], args.stage, args.out)


if __name__ == "__main__":
    main()
