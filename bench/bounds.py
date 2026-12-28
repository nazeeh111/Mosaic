"""Measure two static composition ceilings, including every clean Git pair."""

from __future__ import annotations

import argparse
import difflib
import itertools
import json
import os
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

from mosaic.edits import Edit, edits
from mosaic.workspace import digest

from .evidence import gate, read, save
from .native import apply_bytes, checkout, run, upstream_diff
from .native import read as read_tree
from .sources import DATA, HISTORICAL, build_pool, candidates, manifest, prepare
from .study import Measurements, atomic, patch

HERE = Path(__file__).resolve().parent


def lines(path, before, after):
    old, new = before.splitlines(True), after.splitlines(True)
    offsets = list(itertools.accumulate(map(len, old), initial=0))
    for op, i, j, k, end in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if op != "equal":
            yield Edit(path, offsets[i], offsets[j], "".join(new[k:end]))


def recurring(base, inputs, split):
    support = Counter()
    for tree in inputs:
        support.update({e for p in base for e in split(p, base[p], tree[p])})
    available = sorted((e for e, n in support.items() if n >= 2), key=Edit.key)
    if len(available) > 18:
        raise ValueError("unexpected vocabulary, check the pinned inputs")
    groups = [()]
    for edit in available:
        groups += [g + (edit,) for g in groups if all(not a.collides(edit) for a in g)]
    candidates = {}
    for group in groups:
        tree = base.copy()
        for e in reversed(group):
            value = tree[e.path]
            tree[e.path] = value[: e.start] + e.text + value[e.end :]
        candidates[digest(tree)] = tree
    return candidates, {"recurring": len(available), "compatible_subsets": len(groups)}


def git_pairs(base, trees, root):
    output = {}
    stats = Counter()
    env = {"PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    cache = {}

    def combine(left, original, right):
        if left == right or right == original:
            return left
        if left == original:
            return right
        key = left, original, right
        if key not in cache:
            for filename, text in zip(("left", "base", "right"), key):
                (root / filename).write_bytes(text.encode())
            child = subprocess.run(
                ["git", "merge-file", "--stdout", "left", "base", "right"],
                cwd=root,
                env=env,
                timeout=60,
                capture_output=True,
                check=False,
            )
            if not 0 <= child.returncode <= 127:
                raise ValueError(child.stderr.decode(errors="replace"))
            cache[key] = None if child.returncode else child.stdout.decode()
        return cache[key]

    for a, b in itertools.permutations(trees, 2):
        stats["ordered_pairs"] += 1
        tree = {}
        for p in base:
            merged = combine(a[p], base[p], b[p])
            if merged is None:
                stats["conflicting"] += 1
                break
            tree[p] = merged
        else:
            stats["clean"] += 1
            output[digest(tree)] = tree
    stats["merge_processes"] = len(cache)
    return output, dict(stats)


def choices(base, inputs, pool):
    patches = {pool[name]["sha256"]: t for name, t in inputs.items()}
    distinct = {digest(tree): tree for tree in inputs.values()}
    original = set(distinct) | {digest(base)}
    candidates = {}
    summary = {}
    with tempfile.TemporaryDirectory(prefix="mosaic-merge-") as temp:
        for name, method in (
            ("git", lambda: git_pairs(base, list(distinct.values()), Path(temp))),
            ("tokens", lambda: recurring(base, patches.values(), edits)),
            ("lines", lambda: recurring(base, patches.values(), lines)),
        ):
            start = time.perf_counter()
            trees, report = method()
            keys = sorted(set(trees) - original)
            candidates.update({k: trees[k] for k in keys})
            summary[name] = {
                **report,
                "proposals": keys,
                "generation_s": time.perf_counter() - start,
            }
    return candidates, summary


def confirm(case, base, tree):
    with checkout(case, tests=True) as root:
        apply_bytes(root, patch(base, tree))
        if read_tree(root, case) != tree:
            raise ValueError("Git replay failed")
        result = run(case, root, "oracle")
        if read_tree(root, case) != tree:
            raise ValueError("source edited by repeat check")
        return result


def assess(case, pool, row, root, *, expanded=False):
    pin = manifest(expanded=expanded)
    prepare(pin, case)
    folder = root / case
    folder.mkdir(parents=True, exist_ok=True)
    identity = {
        "production": digest(row),
        "case": pin["tasks"][case],
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
        "scripts": {
            f.stem: digest(f.read_bytes())
            for f in (
                Path(__file__),
                HERE / "oracle.py",
                HERE / "native.py",
                HERE / "study.py",
                HERE / "sources.py",
                HERE.parent / "mosaic" / "edits.py",
            )
        },
    }
    path = folder / "identity.json"
    if path.exists() and read(path) != identity:
        raise ValueError("changed ceiling experiment, use a new directory")
    atomic(path, identity)
    if (folder / "results.json").exists():
        result = read(folder / "results.json")
        if result["identity"] != digest(identity):
            raise ValueError("stale result")
        return result
    measures = Measurements(case, folder)
    with checkout(case, tests=True) as checkout_dir:
        base, inputs = build_pool(case, checkout_dir, pool)
        measures.base = base
        if digest(base) != row["base"] or row["pool"] != pool:
            raise ValueError("pool identity changed")
        trees, methods = choices(base, inputs, pool)
        seal = {name: r["proposals"] for name, r in methods.items()}
        if (folder / "sealed.json").exists() and read(folder / "sealed.json") != seal:
            raise ValueError("static composition changed")
        atomic(folder / "sealed.json", seal)
        print(case, "new trees", len(trees), {k: len(v) for k, v in seal.items()}, flush=True)
        negative = measures.observe(checkout_dir, base, "oracle")
        apply_bytes(checkout_dir, upstream_diff(case, False))
        positive = run(case, checkout_dir, "oracle")
        if negative["passed"] or not negative["executed"] or not positive.get("passed"):
            raise ValueError("control failure")
        # Restore only after verifying the positive control changed source.
        if read_tree(checkout_dir, case) == base:
            raise ValueError("empty positive control")
        for filename, text in base.items():
            (checkout_dir / filename).write_bytes(text.encode())
        for key, tree in sorted(trees.items()):
            record = measures.observe(checkout_dir, tree, "oracle")
            if case == "14531" or record["passed"]:
                path = folder / f"repeat-{key}.json"
                if not path.exists():
                    atomic(path, confirm(case, base, tree))
                repeat = read(path)
                if "error" in repeat:
                    raise ValueError(f"unscored confirmation {key}")
                record["repeat"] = repeat
            if record["tree"] != key:
                raise ValueError("graded tree differs from proposal")
    original = {digest(tree) for tree in inputs.values()}
    failed = all(not row["gates"][k]["passed"] for k in original)
    if failed != row["all_inputs_failed"]:
        raise ValueError("input accounting changed")
    result = {
        "instance": row["instance"],
        "identity": digest(identity),
        "all_inputs_failed": failed,
        "submissions": len(inputs),
        "distinct": len(original),
        "methods": methods,
        "base": gate(negative),
        "positive": gate(positive),
        "extra": {k: gate(measures.tests[k]) for k in sorted(trees)},
    }
    verdicts = result["extra"]
    result["disagreements"] = [
        k for k, row in verdicts.items() if row["passed"] != row.get("repeat", row)["passed"]
    ]
    atomic(folder / "results.json", result)
    print(
        case,
        "confirmed",
        sum(g["passed"] and g["repeat"]["passed"] for g in verdicts.values()),
        "disagreements",
        len(result["disagreements"]),
        flush=True,
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    panel = parser.add_mutually_exclusive_group()
    panel.add_argument(
        "--transfer", action="store_true", help="use the prospective four-case pools"
    )
    panel.add_argument(
        "--expanded",
        action="store_true",
        help="use the larger pools for named calibrated expansion cases",
    )
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if args.expanded:
        studies = (HERE / "results" / "expansion.jsonl").read_bytes().splitlines()
        rows = {
            r["case"]: {**r["expanded"], "pool": r["pool"]}
            for r in map(json.loads, studies)
            if r["status"] == "scored"
        }
        cases = args.cases
        root = args.root or DATA / "bounds-expanded"
    else:
        cohort = "transfer" if args.transfer else "production"
        studies = (HERE / "results" / (cohort + ".jsonl")).read_bytes().splitlines()
        rows = {r["instance"].split("-")[-1]: r for r in map(json.loads, studies)}
        cases = args.cases or (tuple(rows) if args.transfer else HISTORICAL)
        root = args.root or DATA / ("bounds-transfer" if args.transfer else "bounds")
    if not cases or len(cases) != len(set(cases)) or not set(cases) <= set(rows):
        parser.error("expected unique calibrated case numbers in this cohort")
    pools = candidates(manifest(expanded=args.expanded), cases)
    results = [assess(c, pools[c], rows[c], root, expanded=args.expanded) for c in cases]
    if set(cases) == set(HISTORICAL) or args.expanded or args.transfer:
        save(root / "bounds.jsonl", results, lines=True)


if __name__ == "__main__":
    main()
