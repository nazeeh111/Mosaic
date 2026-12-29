"""Matched planning times. No code from archived submissions runs here."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import itertools
import sys
import time
from dataclasses import asdict
from functools import cache
from pathlib import Path

from .evidence import read, require, sha
from .isolation_trial import NAMES, SEED, generate, kernels
from .sources import HISTORICAL, TRANSFER
from .study import atomic
from .verify_fresh import RESULTS, read_gz, write
from .visitor_study import inputs

CASES = [*HISTORICAL, *TRANSFER]
VERSIONS = {
    "parent": "bef5284c5bbefbf60e44572487772642cda07bfe98df9c13e72dd1046253ad27",
    "candidate": "351d21988fc240c048329f90e8fd0e0429e0ad8f1472c5465bd76ad133554d82",
}
ARMS = ["parent", "memo", "candidate"]
TRACES = ("shared", "batch")
OUTPUT = RESULTS / "planning.json.gz"


def load(root, name):
    files = root.resolve() / "mosaic"
    # Only use a reviewed, clean export of each pinned version.
    require(
        sha({f.name: sha(f.read_bytes()) for f in files.glob("*.py")})
        == VERSIONS["parent" if name == "memo" else name],
        "different sources",
    )
    tag = "_planning_" + name
    spec = importlib.util.spec_from_file_location(tag, files / "__init__.py")
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[tag] = pkg
    spec.loader.exec_module(pkg)
    return importlib.import_module(tag + ".edits"), importlib.import_module(tag + ".engine")


def clock():
    return time.perf_counter(), time.process_time()


def since(t):
    wall, cpu = clock()
    return {"seconds": wall - t[0], "cpu": cpu - t[1]}


def construct(module, base, pool, memo):
    if not memo:
        return module.Space(base, pool)
    align, bindings = module.edits, module._bindings

    @cache
    def changes(path, a, b):
        return tuple(align(path, a, b))

    try:
        module.edits = changes
        module._bindings = cache(bindings)
        return module.Space(base, pool)
    finally:
        changes.cache_clear()
        module._bindings.cache_clear()
        module.edits = align
        module._bindings = bindings


def identity(s):
    return sha(
        {
            "edits": {k: asdict(e) for k, e in s.items.items()},
            "masks": s.originals,
            "hints": s.hints,
            "needs": s.needs,
            "conflicts": s.conflicts,
            "pairs": s.wrappers,
            "swaps": s.swaps,
            "size": s.exchange_size,
            "inversions": s.recipes,
            "rendered": [sha(s.render(m)) for m in s.originals],
        }
    )


def measure(lib, name, base, pool, live):
    module, engine = lib
    names = sorted([*NAMES, "joint"])
    scopes = {n: [n + ".py"] for n in NAMES}
    expected = iter(live["trace"]) if live else None

    def observe(tree, role):
        row = next(expected)
        require(sha(tree) == row["tree"] and role == row["role"], "different program")
        return {k: row[k] for k in ("passed", "cached", "unknown")}

    start = clock()
    s = construct(module, base, pool, name == "memo")
    built = since(start)
    if live:
        result = engine.solve(
            s,
            names,
            observe,
            budget=1,
            reduce=False,
            isolate=scopes if live["arm"] == "shared" else None,
            selective=lambda t, k: observe(t, "resolve"),
        )
        total = since(start)
        require(
            next(expected, None) is None
            and result["status"] == live["status"]
            and sha([{k: v for k, v in row.items() if k != "mask"} for row in result["trace"]])
            == sha(live["trace"])
            and sha(result["residual"]) == sha(live["residual"]),
            "different choices",
        )
        selected = (
            result["winner"] if result["winner"] is not None else result["residual"]["witness"]
        )
        require(sha(s.render(selected)) == live["tree"], "different answer")
    return {"build": built, "identity": identity(s), **({"plan": total} if live else {})}


def run(folder, libs, live):
    folder.mkdir(parents=True, exist_ok=True)
    programs = {}
    for case in (*CASES, "shared", "batch"):
        path = folder / (case + ".json")
        if not path.exists():
            if case in TRACES:
                base, visits = generate(kernels(), SEED)
                programs = {sha(t): t for _, t in visits}
            else:
                _, base, programs = inputs(case)
            pool = list(programs.values())
            rows = []
            key = None
            for order in [ARMS, *itertools.permutations(ARMS)]:
                runs = {}
                for arm in order:
                    entry = measure(libs[arm], arm, base, pool, live.get(case))
                    key = key or entry["identity"]
                    require(key == entry.pop("identity"), "changed edit space")
                    runs[arm] = entry
                rows.append({"order": order, "times": runs})
            atomic(
                path,
                {
                    "identity": key,
                    "base": sha(base),
                    "inputs": list(programs),
                    "warmup": rows[0],
                    "trials": rows[1:],
                },
            )
        print(case, len(read(path)["inputs"]), read(path)["identity"][:12], flush=True)
    return {c: read(folder / (c + ".json")) for c in (*CASES, *TRACES)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--parent", required=True, type=Path)
    p.add_argument("--candidate", type=Path, default=Path.cwd())
    p.add_argument("--live", type=Path)
    a = p.parse_args()
    libs = {k: load(a.candidate if k == "candidate" else a.parent, k) for k in ARMS}
    live = {k: read(a.live / (k + ".json")) for k in TRACES} if a.live else read_gz(OUTPUT)["live"]
    experiments = run(a.out, libs, live)
    result = {
        "versions": VERSIONS,
        "trials": experiments,
        "live": live,
        "python": sys.version.split()[0],
    }
    write(a.out / OUTPUT.name, result)


if __name__ == "__main__":
    main()
