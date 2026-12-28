"""Reconstruct the survey pool and materialize patches for review, without executing them."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from .evidence import read, require, sha
from .sources import (
    CASES,
    DATA,
    build_pool,
    candidates,
    manifest,
    prepare,
    read_predictions,
    unpack,
)
from .study import atomic, patch

HERE = Path(__file__).resolve().parent
ROOT = DATA / "fresh"
TASKS = read(HERE / "fresh.json")


def configure():
    lock = manifest(expanded=True)
    for case, task in TASKS.items():
        lock["tasks"][case] = task
        CASES[case] = task["paths"]
    return lock


def load(case):
    paths = ROOT / case
    pool = read(paths / "pool.json")
    objects = {p.stem: read(p) for p in (paths / "trees").glob("*.json")}
    inputs = {r["tree"]: objects[r["tree"]] for name, r in sorted(pool.items()) if "tree" in r}
    require(all(sha(v) == k for k, v in objects.items()), "tree mismatch")
    return pool, objects[read(paths / "base.json")], inputs


def assemble(cases, *, fetch=False):
    lock = configure()
    if fetch:
        for _ in read_predictions(lock, download=True):
            pass
    pools = candidates(lock, cases)
    for case in cases:
        prepare(lock, case)
        folder = ROOT / case
        folder.mkdir(parents=True, exist_ok=True)
        src = folder / "source"
        if not src.exists():
            unpack(case, src, include_tests=False)
        pool = pools[case]
        base, inputs = build_pool(case, src, pool)
        files = {"pool.json": pool, "base.json": sha(base)}
        versions = {sha(t): t for t in [base, *inputs.values()]}
        (folder / "trees").mkdir(exist_ok=True)
        (folder / "review").mkdir(exist_ok=True)
        for key, tree in versions.items():
            files["trees/" + key + ".json"] = tree
            review = folder / "review" / (key + ".patch")
            diff = patch(base, tree)
            if not review.exists():
                review.write_bytes(diff)
            require(review.read_bytes() == diff, "patch drift")
        for name, data in files.items():
            p = folder / name
            if not p.exists():
                atomic(p, data)
            require(read(p) == data, "changed " + name)
        rows = read(DATA / "upstream" / (case + ".files"))
        print(
            case,
            Counter(r.get("exclusion", "eligible") for r in pool.values()),
            len(set(map(sha, inputs.values()))),
            [x["filename"] for x in rows],
            flush=True,
        )
        for k, v in versions.items():
            if k == sha(base):
                continue
            diff = patch(base, v).decode()
            print(
                k[:8],
                len(diff),
                sum(s.startswith(("+", "-")) for s in diff.splitlines()) - 2,
                flush=True,
            )


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--download"]
    require(set(args) <= TASKS.keys(), "unknown case")
    assemble(args or list(TASKS), fetch="--download" in sys.argv)
