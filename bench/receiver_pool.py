"""Preflight and measure 30 archived attempts on each task, without accessing upstream solutions."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections import Counter
from contextlib import contextmanager

from .evidence import ROOT, read, require, sha
from .fresh_search import run, run_candidate
from .native import python
from .relation_study import spent, timer
from .sources import CASES, DATA, build_pool, candidates, manifest, read_predictions, source, unpack
from .study import atomic, patch

FIXTURE = ROOT / "fixtures/receiver_cases.py"
FOLDER = DATA / "receivers"
TASKS = {
    "12489": {
        "id": "sympy__sympy-12489",
        "repo": "sympy/sympy",
        "base": "aa9780761ad8c3c0f68beeef3a0ce5caac9e100b",
        "archive": "9ef5c8ced08228e826d80ae4d8a3105d0796881dcab5843c7c44f9dae4518406",
        "paths": ["sympy/combinatorics/permutations.py"],
        "distinct": 15,
        "checks": 31,
    },
    "14034": {
        "id": "django__django-14034",
        "repo": "django/django",
        "base": "db1fc5cd3c5d36cdb5d0fe4404efd6623dd3e8fb",
        "archive": "48807cbccd24420fb31e8be59b0abb305c9c9dbf340f0fbafcd6cf91d95df5ca",
        "paths": [
            "django/forms/fields.py",
            "django/forms/boundfield.py",
            "django/forms/widgets.py",
        ],
        "distinct": 17,
        "checks": 15,
    },
}


@contextmanager
def interpreter(case):
    saved = os.environ.get("MOSAIC_BENCH_PYTHON")
    if case == "12489":
        os.environ["MOSAIC_BENCH_PYTHON"] = os.environ.get("MOSAIC_LEGACY_PYTHON", sys.executable)
    try:
        yield python(case)
    finally:
        if saved is None:
            os.environ.pop("MOSAIC_BENCH_PYTHON", None)
        else:
            os.environ["MOSAIC_BENCH_PYTHON"] = saved


def pin(path, data):
    if not path.exists():
        atomic(path, data)
    require(read(path) == data, "different receipt " + path.name)


def setup(case, fetch=False):
    start = timer()
    meta = TASKS[case]
    lock = manifest(expanded=True)
    CASES[case] = meta["paths"]
    lock["tasks"][case] = meta
    if fetch:
        for _ in read_predictions(lock, download=True):
            pass
    pool = candidates(lock, [case])[case]
    archive = DATA / "upstream" / f"{case}.tar.gz"
    require(fetch or archive.exists(), "use --fetch or supply the pinned archive")
    source(
        f"https://codeload.github.com/{meta['repo']}/tar.gz/{meta['base']}",
        meta["archive"],
        archive,
    )
    folder = FOLDER / case
    root = folder / "source"
    if not root.exists():
        unpack(case, root, include_tests=False)
    base, inputs = build_pool(case, root, pool)
    trees = {sha(t): t for t in [base, *inputs.values()]}
    require(
        len(pool) == 30
        and len(inputs) == 19
        and len(trees) == meta["distinct"] + 1
        and not any(r.get("exclusion") == "reported_pass" for r in pool.values()),
        "pool changed",
    )
    for name in ("review", "trees", "public"):
        (folder / name).mkdir(exist_ok=True)
    for key, tree in trees.items():
        pin(folder / "trees" / (key + ".json"), tree)
        diff = patch(base, tree)
        file = folder / "review" / (key + ".patch")
        if not file.exists():
            file.write_bytes(diff)
        require(file.read_bytes() == diff, "changed review")
    with interpreter(case) as py:
        version = subprocess.check_output(
            [py, "-IB", "-c", "import sys;print(sys.version.split()[0])"], text=True
        ).strip()
    info = {
        "case": case,
        "task": meta,
        "pool": pool,
        "base": sha(base),
        "trees": list(trees),
        "python": version,
        "fixture": sha(FIXTURE.read_bytes()),
        "archives": sha(lock["submissions"]),
    }
    pin(folder / "pin.json", info)
    if not (folder / "acquisition.json").exists():
        atomic(folder / "acquisition.json", spent(start))
    print(
        case,
        sha(info),
        version,
        len(trees) - 1,
        "distinct",
        Counter(r.get("exclusion", "eligible") for r in pool.values()),
        flush=True,
    )


def load(case):
    folder = FOLDER / case
    info = read(folder / "pin.json")
    require(
        info["task"] == TASKS[case] and info["fixture"] == sha(FIXTURE.read_bytes()),
        "inconsistent task",
    )
    objects = {key: read(folder / "trees" / (key + ".json")) for key in info["trees"]}
    base = objects.pop(info["base"])
    require(
        sha(base) == info["base"]
        and all(
            sha(t) == k and patch(base, t) == (folder / "review" / (k + ".patch")).read_bytes()
            for k, t in objects.items()
        ),
        "altered input",
    )
    return info, base, objects


def observe(case, base, tree):
    folder = FOLDER / case
    key = sha(tree)
    file = folder / "public" / (key + ".json")
    if not file.exists():
        start = timer()
        with interpreter(case):
            row = run_candidate(
                folder / "source", base, tree, lambda: run(case, folder / "source", FIXTURE)
            )
        row["charge"] = spent(start)
        row.pop("tail", None)
        atomic(file, row)
    row = read(file)
    require(row["tree"] == key and row["patch"] == sha(patch(base, tree)), "observation drift")
    checks = row.get("checks")
    if checks is not None:
        require(
            len(checks) == TASKS[case]["checks"] and all(type(v) is bool for v in checks.values()),
            "invalid behavior",
        )
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=["prepare", "measure"])
    p.add_argument("case", choices=TASKS)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    if a.step == "prepare":
        setup(a.case, a.fetch)
        return
    info, base, trees = load(a.case)
    with interpreter(a.case) as py:
        version = subprocess.check_output(
            [py, "-IB", "-c", "import sys;print(sys.version.split()[0])"], text=True
        ).strip()
        require(version == info["python"], "changed interpreter")
    for tree in [base, *trees.values()]:
        row = observe(a.case, base, tree)
        print(
            a.case,
            row["tree"][:10],
            sum(row["checks"].values()) if "checks" in row else row["error"],
            round(row["seconds"], 2),
            flush=True,
        )


if __name__ == "__main__":
    main()
