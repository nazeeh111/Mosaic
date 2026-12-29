"""Grade the frozen relation experiment in fresh, reviewed checkouts."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .native import apply_bytes, checkout, run
from .observe_sets import CASE, DATA
from .promotion_grade import independent
from .promotion_search import pinned
from .relation_study import HELD, OUTPUT, design, spent, timer
from .study import atomic
from .verify_fresh import read_gz
from .verify_promotion import PUBLIC

CONTROLS = ["base", "reference", "prior", "prior_single", "greedy"]
DRIVERS = (
    "oracle.py",
    "native.py",
    "fixtures/product_panel.py",
    "promotion_grade.py",
    "relation_grade.py",
    "fixtures/relation_panel.py.in",
    "fixtures/sets_file.py",
)
PUBLIC_SEAL = "786a7330690f8d6c5ba7dd1b246a2bbce04fa85bddd688c747490905b04f8e08"


def schedule(data):
    require(
        data["seal"] == PUBLIC_SEAL == sha({k: v for k, v in data.items() if k != "seal"}),
        "unsealed decisions",
    )
    for stage in ("upstream", "extra", "panel", "file"):
        for name in CONTROLS + data["passes"]:
            yield stage, name, 1
        for name in data["passes"]:
            yield stage, name, 2


def measure(root, stage, python):
    if stage == "upstream":
        return run(CASE, root, "oracle")
    if stage == "panel":
        return independent(root)
    script = ROOT / (
        "fixtures/relation_panel.py.in" if stage == "extra" else "fixtures/sets_file.py"
    )
    env = {"HOME": str(root), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "TZ": "UTC"}
    start = timer()
    try:
        child = subprocess.run(
            [python, "-IB", str(script), str(root), str(DATA / "deps")],
            cwd=root,
            check=False,
            capture_output=True,
            env=env,
            timeout=1200,
        )
    except subprocess.TimeoutExpired:
        return {"error": "timeout", **spent(start)}
    row = {"exit": child.returncode, "stderr": sha(child.stderr), **spent(start)}
    try:
        require(child.returncode == 0, "observer failed")
        value = json.loads(child.stdout)
        if stage == "extra":
            require(value.pop("origin") == str(root / "sympy"), "wrong checkout")
            require(value["schema"] == 1 and len(value["probes"]) == 682, "incomplete panel")
        else:
            require(type(value) is dict and value, "missing test file outcomes")
        row.update(answers=value, digest=sha(value))
    except (KeyError, TypeError, ValueError):
        row.update(error="invalid response", tail=child.stderr.decode(errors="replace")[-1200:])
    return row


def grade(folder, pool, review, stage):
    start = timer()
    data = read_gz(OUTPUT)
    tasks = list(schedule(data))
    trees, meta = design(pool)
    for key in ("setup", "planning"):
        meta[key] = data["plan"][key]
    require(sha(meta) == sha(data["plan"]), "changed proposals")
    python = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    version = subprocess.check_output(
        [python, "-IB", "-c", "import sys;print(sys.version.split()[0])"], text=True
    ).strip()
    require(version == read_gz(PUBLIC)["identity"]["python"], "different interpreter")
    folder.mkdir(parents=True, exist_ok=True)
    digests = {n: sha((ROOT / n).read_bytes()) for n in DRIVERS}
    require(digests["fixtures/relation_panel.py.in"] == HELD, "changed observer")
    pinned(folder / "pin.json", {"public": data["seal"], "python": version, "drivers": digests})
    path = folder / f"setup-{stage}.json"
    if not path.exists():
        atomic(path, spent(start))
    for group, name, trial in tasks:
        if group != stage:
            continue
        file = folder / f"{stage}-{name}-{trial}.json"
        reviewed = (review / f"{name}.patch").read_bytes()
        require(sha(reviewed) == data["results"][name]["patch"], "unreviewed program")
        key = data["results"][name]["tree"]
        if not file.exists():
            start = timer()
            with checkout(CASE, tests=stage in ("file", "upstream")) as root:

                def current():
                    return {p: (root / p).read_bytes().decode() for p in trees["base"]}

                require(current() == trees["base"], "base drift")
                if reviewed:
                    apply_bytes(root, reviewed)
                require(current() == trees[name], "wrong bytes")
                result = measure(root, stage, python)
                require(current() == trees[name], "source changed")
            result.update(tree=key, patch=sha(reviewed), charge=spent(start))
            atomic(file, result)
        row = read(file)
        require(row["tree"] == key and row["patch"] == sha(reviewed), "wrong program")
        outcome = row.get("error") or row.get("passed")
        if stage == "file" and "answers" in row:
            outcome = dict(Counter(row["answers"].values()))
        if stage == "extra" and "answers" in row:
            outcome = dict(Counter(r["status"] for r in row["answers"]["probes"]))
        print(file.stem, outcome, round(row["charge"]["seconds"], 2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("upstream", "panel", "extra", "file"))
    p.add_argument("--pool", type=Path, required=True)
    p.add_argument("--review", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    grade(a.out.resolve(), a.pool.resolve(), a.review.resolve(), a.stage)


if __name__ == "__main__":
    main()
