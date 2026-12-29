"""Compare independent recovery methods on public observations from archived programs."""

from __future__ import annotations

import argparse
import ast
import gzip
import itertools
import json
import re
import sys
import time
import warnings
from collections import Counter
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.workspace import canonical

from .collective_data import LOCK, inventory
from .collective_runtime import build, clock, spent
from .evidence import require, sha
from .rebase import proposals as rebase

PATH = "unit.py"
CAP = 8
METHODS = (
    "whole",
    "consensus",
    "greedy",
    "evolve",
    "additive",
    "paired",
    "adaptive",
    "propagate",
    "rebase",
    "local",
    "compose",
)
ORDER = sorted(LOCK["samples"], key=lambda name: sha(["team-v1", name]))
TEAMS = {chr(65 + i): ORDER[i::4] for i in range(4)}
DATA_ID = "e7be580aadd8b1098620b88c770e69afc6e413de3f171fd4cde85da33548a07f"


def write(path, value):
    with path.open("xb") as stream:
        stream.write(gzip.compress(canonical(value).encode(), mtime=0))


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def load_panel(phase):
    require(sys.version_info[:2] == (3, 14), "use CPython 3.14 for the source normalization")
    cases, counts, wasm = inventory()
    require(sha(cases) == DATA_ID, "input roster changed")
    return [c for c in cases if (c["n"] % 4 == 0) == (phase == "development")], counts, wasm


def unit(text):
    return {PATH: text}


def base(case):
    return unit(f"def {case['fn']}({', '.join(case['args'])}):\n    pass\n")


def local_edits(src):
    """One-donor challenger. Strictness changes, common input operations and zero guards."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        fn = ast.parse(src).body[0]
    for match in re.finditer(r"(?<= )([<>]=?)(?= )", src):
        token = match[1]
        yield (
            src[: match.start()]
            + (token[0] if len(token) == 2 else token + "=")
            + src[match.end() :]
        )
    head, body = src.split("\n", 1)
    for pattern in (
        "{x} = {x}.strip()",
        "{x} = {x}.lower()",
        "{x} = sorted({x})",
        "if {x} == 0:\n        return []",
        "{x} = abs({x})",
        "if not {x}:\n        return False",
    ):
        for arg in fn.args.args:
            yield head + "\n    " + pattern.format(x=arg.arg) + "\n" + body


def static(method, trees, root, known, target, observe):
    """Charge both competing proposers for every new program submitted."""
    if method == "rebase":
        stream = (tree for tree, _ in rebase(trees, known, root, limit=CAP))
    else:
        best = sorted(
            known.keys() - {root}, key=lambda k: (-known[k].bit_count(), len(trees[k][PATH]), k)
        )
        groups = [local_edits(trees[k][PATH]) for k in best[:2]]
        stream = (unit(src) for group in itertools.zip_longest(*groups) for src in group if src)
    tried = []
    for tree in stream:
        key = sha(tree)
        if key in known:
            continue
        known[key] = observe(tree)
        tried.append(key)
        if known[key] == target or len(tried) == CAP:
            break
    best = min(known, key=lambda k: (-known[k].bit_count(), k))
    return tried, best, "observed", None


def search(method, root, pool, programs, results, width, submit, seed, spaces=None):
    target = (1 << width) - 1
    trees = {k: programs[k] for k in [root, *pool]}
    known = {k: results[k][0] for k in trees}
    if target in known.values():
        return {"status": "passing-input"}
    if len(set(pool) - {root}) < 2:
        return {"status": "insufficient"}
    start = time.perf_counter()

    def observe(tree):
        key = sha(tree)
        verdict = submit(tree[PATH])
        require(results.setdefault(key, verdict) == verdict, "conflicting public checks")
        programs[key] = tree
        return verdict[0]

    if method in ("local", "rebase"):
        trials, selected, scope, site = static(method, trees, root, known, target, observe)
    else:
        # Sharing is opt-in and scoped to one problem. Only the edit
        # vocabulary and syntax checks are reusable. Each solve starts over.
        key = (root, tuple(pool), method == "compose", method == "propagate")
        space = spaces.get(key) if spaces is not None else None
        if space is None:
            space = Space(
                trees[root],
                [trees[k] for k in pool],
                compose=method == "compose",
                propagate=method == "propagate",
            )
            if spaces is not None:
                spaces[key] = space

        def measure(tree, role):
            return {"passed": known[sha(tree)] if role in ("base", "input") else observe(tree)}

        out = solve(
            space,
            list(map(str, range(width))),
            measure,
            budget=CAP,
            seed=seed,
            method="adaptive" if method in ("compose", "propagate") else method,
        )
        trials = [r["tree"] for r in out["trace"] if r["role"] == "search"]
        require(out["attempts"] == len(trials), "proposal accounting")
        choice = out["winner"] if out["winner"] is not None else out["residual"]["witness"]
        selected = sha(space.render(choice))
        scope = "enumerated" if out["exhaustive"] else "observed"
        site = None
        if choice in space.compositions:
            item = space.compositions[choice]
            site = [item["kind"], *[sha(space.render(item[k])) for k in ("anchor", "provider")]]
    again = submit(programs[selected][PATH])
    require(again == results[selected], "replay disagreed with original observation")
    return {
        "status": "proposed" if again[0] == target else "miss",
        "trials": trials,
        "selected": selected,
        "repeat": again,
        "scope": scope,
        "operation": site,
        "wall": round(time.perf_counter() - start, 6),
    }


def cohort(identities, passed, target):
    identities = dict(sorted(identities.items(), key=lambda pair: pair[1][0]))
    groups = {
        k: [oid for oid, names in identities.items() if set(names).intersection(team)]
        for k, team in TEAMS.items()
    }
    groups["failed"] = [k for k in identities if passed[k][0] != target]
    for i, pair in enumerate(itertools.combinations(identities, 2)):
        groups[f"pair-{i}"] = list(pair)
    return groups


def episode(case, method, submit, *, spaces=None):
    """No hidden results enter the search. Each group receives only its own programs."""
    start = time.perf_counter()
    origin = base(case)
    root = sha(origin)
    width = len(case["public"])
    names = {sha(unit(s)): models for s, models in case["variants"].items()}
    programs = {root: origin, **{sha(unit(s)): unit(s) for s in case["variants"]}}
    results = {k: submit(tree[PATH]) for k, tree in programs.items()}
    groups = cohort(names, results, (1 << width) - 1)
    decisions = {}
    for i, (key, group) in enumerate(groups.items()):
        row = search(
            method, root, group, programs, results, width, submit, 1000 * case["n"] + i, spaces
        )
        decisions[key] = row
    return {
        "id": case["n"],
        "width": width,
        "base": root,
        "inputs": names,
        "groups": groups,
        "measures": results,
        "decisions": decisions,
        "wall": round(time.perf_counter() - start, 6),
    }, programs


def run(cases, runtime, method):
    start = clock()
    rows = []
    with runtime.session() as (setup, submit):
        for case in cases:
            setup(case)
            row, _ = episode(case, method, submit)
            rows.append(row)
            print(
                case["n"],
                method,
                dict(Counter(v["status"] for v in row["decisions"].values())),
                flush=True,
            )
    return {"method": method, "rows": rows, "time": spent(start)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("development", "transfer"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--method", choices=METHODS, nargs="+")
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=False)
    start = clock()
    cases, counts, blob = load_panel(args.phase)
    with build(blob) as runtime:
        meta = {
            "phase": args.phase,
            "screen": counts,
            "data": DATA_ID,
            "python": sys.version,
            "runtime": runtime.version,
            "teams": TEAMS,
            "methods": args.method or METHODS,
            "budget": CAP,
            "setup": spent(start),
            "recovery_model_calls": 0,
            "original_usd": None,
            "original_seconds": None,
        }
        write(args.folder / "panel.json.gz", meta)
        print(meta, flush=True)
        for method in args.method or METHODS:
            report = run(cases, runtime, method)
            print(method, report["time"], flush=True)
            write(args.folder / f"{method}.json.gz", report)
    cost = spent(start)
    write(args.folder / "total.json.gz", cost)
    print("Total", cost, flush=True)


if __name__ == "__main__":
    main()
