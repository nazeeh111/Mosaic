"""Fresh Git reapplication and differential checks on all nominated interface repairs."""

from __future__ import annotations

import argparse
import json
import os
import resource
import subprocess
import time
from pathlib import Path

from mosaic.workspace import digest

from .evidence import read
from .native import HERE, apply_bytes, checkout, python, upstream_diff
from .native import read as source
from .propagation import FOCUS
from .sources import DATA, manifest, prepare
from .study import atomic


def invoke(case, root, seed):
    start = time.monotonic()
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    p = subprocess.run(
        [
            python(case),
            "-s",
            "-S",
            "-B",
            HERE / "interface_grid.py",
            case,
            root,
            DATA / "deps",
            "grid",
        ],
        cwd=root,
        timeout=600,
        check=True,
        capture_output=True,
        env={
            "PATH": os.defpath,
            "LANG": "C",
            "PYTHONHASHSEED": str(seed),
            "HOME": str(root),
            "LC_ALL": "C",
            "TZ": "UTC",
        },
    )
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return json.loads(p.stdout), {
        "wall": time.monotonic() - start,
        "cpu": after.ru_utime + after.ru_stime - child.ru_utime - child.ru_stime,
    }


def verify(case, folder):
    prepare(manifest(expanded=True), case)
    score = read(folder / "score.json")
    if not score["all_failed"] or score["case"] != case:
        raise ValueError("different study")
    targets = {r["solution"] for r in score["methods"] if r["solution"]}
    grid = folder / "matched"
    grid.mkdir(exist_ok=True)
    checkers = [
        digest((HERE / name).read_bytes()) for name in ("interface_grid.py", "expanded_edges.py")
    ]
    trials = {}
    references = {}
    seeds = (0, 7)
    for key in ["reference", "base", *sorted(targets)]:
        payload = (
            upstream_diff(case, False)
            if key == "reference"
            else b""
            if key == "base"
            else (folder / (key + ".patch")).read_bytes()
        )
        if key in targets and digest(payload) != score["gates"][key]["patch"]:
            raise ValueError("wrong patch")
        trials[key] = []
        for i, seed in enumerate(seeds):
            out = grid / f"{key}-{i}.json"
            identity = digest([score["version"], checkers, key, seed, digest(payload)])
            if not out.exists():
                with checkout(case, tests=False) as root:
                    if digest(source(root, case)) != score["base"]:
                        raise ValueError("base drift")
                    if payload:
                        apply_bytes(root, payload)
                    original = source(root, case)
                    if key in targets and digest(original) != key:
                        raise ValueError("reapplication mismatch")
                    observed, cost = invoke(case, root, seed)
                    if source(root, case) != original:
                        raise ValueError("candidate changed disk")
                atomic(
                    out,
                    {"key": identity, "data": observed, "digest": digest(observed), "cost": cost},
                )
            record = read(out)
            observed = record["data"]
            if record["key"] != identity or record["digest"] != digest(observed):
                raise ValueError("stale grid")
            if key == "reference":
                if len(observed) != (216 if case == "15103" else 996) or (
                    case == "15103" and not all(r[3] for r in observed)
                ):
                    raise ValueError("unexpected control size or missing behavior")
                references[seed] = observed
            reference = references[seed]
            bad = [j for j, (a, b) in enumerate(zip(observed, reference, strict=True)) if a != b]
            trials[key].append(
                {
                    "digest": record["digest"],
                    "seed": seed,
                    "differences": len(bad),
                    "indices": bad,
                    **record["cost"],
                }
            )
            print(case, key[:10], i, len(observed), len(bad), flush=True)

    if any(not item["differences"] for item in trials["base"]):
        raise ValueError("negative control passed")
    atomic(
        folder / "grids.json", {"count": len(reference), "results": trials, "checkers": checkers}
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=FOCUS)
    p.add_argument("--out", type=Path, default=DATA / "propagation")
    args = p.parse_args()
    verify(args.case, args.out / args.case)
