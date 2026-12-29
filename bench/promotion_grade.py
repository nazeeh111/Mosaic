"""Recreate nominations from sealed public decisions, then grade only reviewed patches."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .alignment_study import costs, run_search
from .evidence import ROOT, require, sha
from .native import apply_bytes, checkout, run, upstream_diff
from .observe_sets import CASE, DATA, programs
from .promotion_search import CHECKS, invoke, materialize, pinned
from .study import atomic, patch
from .verify_promotion import PUBLIC, public, read_gz

PANEL = ROOT / "fixtures/product_panel.py"


def nominations(data, base, inputs, out):
    summary = public(data)
    wanted = {row["winner"] for row in summary.values()} - {None}
    variants, meta = materialize(base, inputs)
    for field in ("route", "alone", "proposals"):
        require(meta[field] == data["plan"][field], "different generator")
    trees = {sha(t): t for t in variants.values() if sha(t) in wanted}

    def lookup(t):
        key = sha(t)
        row = data["runs"][key]
        require(sha(patch(base, t)) == row["patch"], "unseen patch")
        if key in wanted:
            trees[key] = t
        return row

    for arm, item in data["decisions"].items():
        if not item["winner"]:
            continue
        result = run_search(arm, base, inputs, CHECKS, lookup)
        for field in ("winner", "trace", "status"):
            require(result[field] == item[field], "different search decision")
    require(trees.keys() == wanted, "missing candidate")
    out.mkdir(parents=True, exist_ok=True)
    for k, t in trees.items():
        diff = patch(base, t)
        dest = out / (k + ".patch")
        require(sha(diff) == data["runs"][k]["patch"], "patch mismatch")
        if not dest.exists():
            with dest.open("xb") as f:
                f.write(diff)
        require(dest.read_bytes() == diff, "changed file")
    print("review", out, sorted(w[:8] for w in wanted), flush=True)


def independent(root):
    start, cpu = time.monotonic(), costs()
    executable = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    command = [executable, "-IB", str(PANEL), str(root), str(DATA / "deps")]
    env = {"HOME": str(root), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "TZ": "UTC"}
    try:
        child = subprocess.run(
            command, cwd=root, check=False, capture_output=True, env=env, timeout=1200
        )
    except subprocess.TimeoutExpired:
        row = {"error": "timeout"}
    else:
        row = {"exit": child.returncode, "stdout": sha(child.stdout), "stderr": sha(child.stderr)}
        try:
            require(not child.returncode, "observer failed")
            answers = json.loads(child.stdout)
            require(set(answers) == {"cases", "counts", "rewrites"}, "bad table")
            row["answers"] = answers
        except (ValueError, TypeError):
            row["error"] = "invalid response"
            row["tail"] = child.stderr.decode(errors="replace")[-1200:]
    return {**row, "seconds": time.monotonic() - start, "cpu": costs() - cpu}


def grade(out, stage, data, base):
    selected = sorted({r["winner"] for r in public(data).values()} - {None})
    tasks = [("base", "base"), ("reference", "reference")]
    tasks.extend((name, key) for name in ("first", "repeat") for key in selected)
    if stage == "control":
        tasks = [("reference", "reference")]
    for group, k in tasks:
        label = group if group == k else group + "-" + k
        path = out / (stage + "-" + label + ".json")
        if path.exists():
            print("present", label, flush=True)
            continue
        start, cpu = time.monotonic(), costs()
        with checkout(CASE, tests=stage == "upstream") as root:

            def current():
                return {p: (root / p).read_bytes().decode() for p in base}

            require(current() == base, "base drift")
            if k == "reference":
                change = upstream_diff(CASE, False)
            elif k == "base":
                change = b""
            else:
                change = (out / "review" / (k + ".patch")).read_bytes()
                require(sha(change) == data["runs"][k]["patch"], "reviewed bytes changed")
            if change:
                apply_bytes(root, change)
            tree = sha(current())
            if k in selected:
                require(tree == k, "Git applied a different proposal")
            if stage == "upstream":
                result = run(CASE, root, "oracle")
            elif stage == "panel":
                result = independent(root)
            else:
                result = invoke(root)
            require(tree == sha(current()), "source changed while checking")
        result.update(
            elapsed=time.monotonic() - start, child_cpu=costs() - cpu, tree=tree, patch=sha(change)
        )
        atomic(path, result)
        outcome = result.get("passed", result.get("error", "observed"))
        print(stage, label[:15], outcome, round(result["elapsed"], 2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("prepare", "control", "upstream", "panel"))
    p.add_argument("--pool", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    data = read_gz(PUBLIC)
    base, trees = programs(args.pool.resolve())
    inputs = {k: t for k, t in trees.items() if t != base}
    executable = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    version = subprocess.check_output(
        [executable, "-IB", "-c", "import sys;print(sys.version.split()[0])"], text=True
    ).strip()
    require(version == data["identity"]["python"], "different interpreter")
    pinned(
        out / "pin.json",
        {
            "public": data["seal"],
            "python": version,
            "drivers": {
                n: sha((ROOT / (n + ".py")).read_bytes())
                for n in (
                    "oracle",
                    "native",
                    "promotion_grade",
                    "fixtures/product_panel",
                    "fixtures/promotion",
                )
            },
        },
    )
    if args.stage == "prepare":
        nominations(data, base, inputs, out / "review")
        return
    require((out / "review").is_dir(), "prepare and inspect the patches first")
    grade(out, args.stage, data, base)


if __name__ == "__main__":
    main()
