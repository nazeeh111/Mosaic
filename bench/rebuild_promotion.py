"""Rebuild the frozen SymPy proposals from the 30 archives, without Mosaic or the search code."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from .rebuild_django import archive, identity, submit, syntax
from .verify_fresh import read_gz
from .verify_recovery import HERE, RESULTS, export, read, require, sha, unpack, verified

CASE = "20438"
TYPES = "sympy/sets/sets.py"
EQUALITY = "sympy/sets/handlers/comparison.py"
SUBSET = "sympy/sets/handlers/issubset.py"
PATHS = [TYPES, EQUALITY, SUBSET, "sympy/core/relational.py"]
PUBLIC = RESULTS / "promotion-search.json.gz"


def record():
    return next(
        r
        for r in map(json.loads, (RESULTS / "expansion.jsonl").read_bytes().splitlines())
        if r.get("case") == CASE
    )


def witnesses(data):
    task = read(HERE / "expansion.json")["tasks"][CASE]
    base = unpack(verified(data / "upstream" / (CASE + ".tar.gz"), task["archive"]), PATHS)
    original = record()
    require(identity(base) == original["expanded"]["base"], "base mismatch")
    roster, workers = {}, {}
    for _, name, rows, reported in archive(data, {CASE: task}):
        known = original["pool"][name]
        item = roster[name] = {"success": reported, "entries": len(rows)}
        if len(rows) != 1:
            require("tree" not in known, "missing eligible input")
            continue
        delta = (rows[0].get("model_patch") or "").encode()
        item["patch"] = sha(delta) if delta else None
        require(item["patch"] == known["sha256"], "source changed")
        files = {}
        view = item["files"] = {}
        for path in PATHS:
            with tempfile.TemporaryDirectory(prefix="mosaic-archive-") as tmp:
                status, value = submit(Path(tmp).resolve(), {path: base[path]}, delta)
            view[path] = {"status": status}
            if value:
                view[path].update(file=sha(value[path]), syntax=syntax(value[path]))
                files.update(value)
            elif status == "unchanged":
                files[path] = base[path]
        if files.keys() == base.keys():
            key = item["tree"] = identity(files)
            if "tree" in known:
                require(known["tree"] == key and not reported, "changed application")
                workers[key] = files
    require(len(roster) == 30 and len(workers) == 18, "incomplete applications")
    return base, workers, roster


def rebuild(base, workers, plan):
    """A fixed recipe independent of the Python discovery grammar."""
    origins = plan["route"]
    source = workers[origins["provider"]]
    require(
        b"return self.rewrite(FiniteSet).is_subset(other)" in workers[origins["use"]][TYPES]
        and b"def _eval_is_subset(self, other):" in workers[origins["override"]][TYPES]
        and b"if isinstance(other, FiniteSet):" in workers[origins["override"]][TYPES],
        "missing roles",
    )
    lines = base[TYPES].splitlines(True)
    block = b"".join(source[TYPES].splitlines(True)[867:877])
    require(b"def _eval_rewrite_as_FiniteSet" in block, "missing conversion")
    route = b"""
    def _eval_is_subset(self, other):
        if isinstance(other, FiniteSet):
            value = self.rewrite(FiniteSet)
            if isinstance(value, FiniteSet) and not isinstance(value, ProductSet):
                return value.is_subset(other)
"""
    pair = b"""

@dispatch(ProductSet, FiniteSet)
def _eval_is_eq(a, b):
    value = a.rewrite(FiniteSet)
    if isinstance(value, FiniteSet) and not isinstance(value, ProductSet):
        return _eval_is_eq(value, b)


@dispatch(FiniteSet, ProductSet)
def _eval_is_eq(a, b):
    value = b.rewrite(FiniteSet)
    if isinstance(value, FiniteSet) and not isinstance(value, ProductSet):
        return _eval_is_eq(a, value)
"""
    trees = {}
    for label, key in plan["proposals"].items():
        tree = base.copy()
        extra = route if label in ("joint", "override") else b""
        tree[TYPES] = b"".join(lines[:866] + [b"\n", block, extra] + lines[866:])
        if label in ("joint", "dispatch", "single-dispatch"):
            tree[EQUALITY] += pair
        if label.startswith("single"):
            tree[SUBSET] = source[SUBSET]
        require(identity(tree) == key, "failed reconstruction: " + label)
        trees[key] = tree
    return trees


def summary(base, trees, roster):
    results = {}
    for key, tree in trees.items():
        required = {}
        for path, v in tree.items():
            if v == base[path]:
                continue
            require(syntax(v), "invalid proposal")
            required[path] = {"file": sha(v), "syntax": syntax(v)}
        results[key] = {"changes": required, "patch": sha(export(base, tree))}
    return {"roster": roster, "programs": results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("--file", type=Path, default=PUBLIC)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    data = read_gz(args.file)
    base, workers, roster = witnesses(args.data)
    trees = rebuild(base, workers, data["plan"])
    expected = read_gz(RESULTS / "promotion-roster.json.gz")
    evidence = summary(base, trees, roster)
    require(all(expected[n] == v for n, v in evidence.items()), "changed archive comparison")
    # The sealed greedy proposal is a whole-file splice from two submitted versions.
    other = "1909cbdbb340c4dbef2348170eb2f2fb09f24257c0e7679225bbe91b43aa0ecd"
    relation = "sympy/core/relational.py"
    combined = {**workers[data["plan"]["route"]["provider"]], relation: workers[other][relation]}
    extra = data["decisions"]["greedy"]["winner"]
    require(identity(combined) == extra, "greedy source changed")
    trees[extra] = combined
    for label, key in {**data["plan"]["proposals"], "greedy": extra}.items():
        delta = export(base, trees[key])
        require(sha(delta) == data["runs"][key]["patch"], "wrong patch")
        print(label, key, sum(r.get("tree") == key for r in roster.values()), "matches")
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            with (args.out / (label + ".patch")).open("xb") as f:
                f.write(delta)


if __name__ == "__main__":
    main()
