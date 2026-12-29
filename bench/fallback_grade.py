"""Reconstruct the public choices before running three independent acceptance checks."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from .evidence import require, sha
from .fallback_pool import CASE, LOCK
from .fallback_trial import CHECK, elapsed, fixture, store, tick
from .fallback_verify import PUBLIC, reconstruct, verify_views
from .native import DATA, HERE, apply_bytes, checkout, prepare, python, read, run, upstream_diff
from .study import atomic, patch
from .verify_fresh import read_gz

BLIND = HERE / "fixtures/fallback_independent.py.in"
HIDDEN = "4590ce7fc11bbba43761defebeafe4ec3870ac29a282fef541432cf6453166f2"
SEALED = "f00dc6054f8f18c9b5e23ffa79c6483f19e187af8942b789154f8926b4841fc1"


def private(root):
    p = subprocess.run(
        [python(CASE), "-I", "-B", str(BLIND), str(root), str(DATA / "deps")],
        cwd=root,
        capture_output=True,
        timeout=360,
        check=False,
        env={"LANG": "C", "PATH": os.defpath, "HOME": str(root), "TZ": "UTC", "LC_ALL": "C"},
    )
    result = json.loads(p.stdout)
    require(
        p.returncode in (0, 1)
        and p.returncode == int(not result["ok"])
        and result["total"] == 9
        and len(result["failed"]) == 9 - result["passed"],
        "independent setup",
    )
    return result


def exercise(base, tree, upstream):
    start = tick()
    diff = upstream_diff(CASE, False) if upstream else patch(base, tree)
    with checkout(CASE, tests=True) as root:
        require(base == read(root, CASE), "unexpected source checkout")
        if diff:
            apply_bytes(root, diff)
        require(tree == read(root, CASE), "different applied tree")
        setup = elapsed(start)
        before = tick()
        tests = run(CASE, root, "oracle")
        require(
            "error" not in tests and tests["executed"] == 26 and tests["skipped"] == 0,
            "missing upstream methods",
        )
        tests.pop("tail", None)
        upstream_cost = elapsed(before)
        before = tick()
        html = fixture(root, "html")
        require(html["comparisons"] == 360, "incomplete HTML check")
        html_cost = elapsed(before)
        before = tick()
        blind = private(root)
        blind_cost = elapsed(before)
        require(tree == read(root, CASE), "source changed by tests")
    return {
        "tree": sha(tree),
        "patch": sha(diff),
        "upstream": tests,
        "markup": html,
        "blind": blind,
        "preparation": setup,
        "suite_time": [upstream_cost, html_cost, blind_cost],
        "total": elapsed(start),
    }


def main(folder):
    started = tick()
    dest = folder / "grade.json.gz"
    require(not dest.exists(), "grade already complete")
    require(
        sha(PUBLIC.read_bytes()) == SEALED and sha(BLIND.read_bytes()) == HIDDEN, "seal changed"
    )
    verify_views()
    prepare(LOCK, CASE)
    record = read_gz(PUBLIC)
    base, sources = reconstruct(record)
    selected = record["methods"]["agreement"]["best"]
    require(set(record["confirm"]) - set(record["inputs"]) == {selected}, "unaccounted nomination")
    # The previously calibrated upstream control shares the nominated source.
    # Apply the PR diff separately and still test the exported bytes twice.
    pairs = [
        ("base", record["base"]),
        ("positive", selected),
        *[(f"donor-{i}", key) for i, key in enumerate(record["inputs"])],
        ("proposal-1", selected),
        ("proposal-2", selected),
    ]
    identity = sha(
        [
            SEALED,
            HIDDEN,
            sha(CHECK.read_bytes()),
            sha((HERE / "oracle.py").read_bytes()),
            sha(Path(python(CASE)).read_bytes()),
            LOCK["tasks"][CASE],
        ]
    )
    folder.mkdir(exist_ok=True, parents=True)
    setup = elapsed(started)
    results = {}
    for name, key in pairs:
        path = folder / f"{name}.json"
        if path.exists():
            item = json.loads(path.read_bytes())
            info = item["record"]
            require(
                info["tree"] == key and item["id"] == sha([identity, name, info]),
                "changed measurement",
            )
        else:
            info = exercise(base, sources[key], name == "positive")
            atomic(path, {"record": info, "id": sha([identity, name, info])})
        results[name] = info
        print(name, info["upstream"]["passed"], info["markup"], info["blind"], flush=True)
    store(
        dest,
        {
            "public": SEALED,
            "oracle": HIDDEN,
            "environment": identity,
            "setup": setup,
            "results": results,
            "total": elapsed(started),
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    main(parser.parse_args().work)
