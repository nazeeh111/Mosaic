"""Rebuild all nominations from the archives using only previously recorded checks."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evidence import require, sha
from .independent_pool import difference, plan
from .independent_pool_inputs import inputs, roster
from .independent_pool_verify import load, verify
from .sources import apply


def recreate(public, number, case, files):
    """Verify decisions and Git patch identity before spending independent executions."""
    record = public["cases"][number]
    require(sha(case) == record["case"] and case["pool"] == record["pool"], "pool drift")
    before = case["base"]
    versions = case["inputs"]
    require(
        sha(before) == record["base"] and sha(case["positive"]) == record["positive"],
        "control drift",
    )
    support = sha({p: sha(b) for p, b in files.items()})
    require(support == record["support"] == case["support"], "checkout drift")
    table = record["observations"]
    trees = {sha(before): before, **versions}
    selected = {}

    def lookup(tree):
        return table[sha(tree)]

    for method in public["methods"]:
        row, tested = plan(number, method, before, versions, files, lookup)
        choice = row["selected"]
        patch = difference(before, tested[choice])
        frozen = record["decisions"][method]
        expected = {k: v for k, v in frozen.items() if k != "planning"}
        require(sha({**row, "patch": sha(patch)}) == sha(expected), "different proposal order")
        trees.update(tested)
        selected[choice] = patch
    require(trees.keys() == table.keys(), "unreconstructed program")
    for oid, patch in selected.items():
        tree = apply(before, patch.decode()) if patch else before
        require(tree == trees[oid] and sha(tree) == oid, "Git application")
    return trees, selected


def repeat(public):
    verify(public)
    data = roster()
    for n, files, base, positive in inputs():
        case = data[n]
        require(base == case["base"] and positive == case["positive"], "archive changed")
        trees, patches = recreate(public, n, case, files)
        yield n, files, trees, patches


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("--output", type=Path, help="new private directory for exported patches")
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(exist_ok=False, parents=True)
    for n, _, trees, patches in repeat(load(args.public)):
        if args.output:
            for key, patch in patches.items():
                (args.output / f"{n}-{key}.patch").write_bytes(patch)
        print(n, len(trees), "programs verified", len(patches), "selections replayed", flush=True)
