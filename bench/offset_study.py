"""Can discarded boundary changes contribute to a repair on unseen inputs?

Use only the prior public outcomes for the original programs. A full
measurement session in WASI is used for every eligible task. Static
replay regenerates the same source without measuring any reserved case.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from mosaic.offsets import queue
from mosaic.switches import decide

from .collective import PATH, base, read, unit, write
from .collective_data import LOCK
from .collective_data import ROOT as CACHE
from .collective_runtime import build, clock, spent
from .evidence import ROOT, require, sha
from .evidence import read as checkpoint
from .mbpp_inputs import inventory
from .mbpp_study import PANEL, RUNTIME
from .study import atomic
from .switch_study import render

INPUT = "165e0150767c2cdbe407629013f7cb55b3ed5cdc8e0cfe8ca1af6a7008484abb"
METHODS = ("bounds", "lexical")
FILES = (
    "offset_study.py",
    "switch_study.py",
    "mbpp_inputs.py",
    "collective_runtime.py",
    "collective_guest.py",
    "collective_judge.py",
    "../mosaic/offsets.py",
    "../mosaic/switches.py",
    "../mosaic/call_facts.py",
)


def plan(case, info, ask):
    group = info["pools"][0]
    pool = group["members"]
    width = info["width"]
    target = 2**width - 1
    blank = base(case)
    source = {sha(unit(s)): s for s in case["variants"]}
    # Do not expose a single passing original, fallback or previous trial.
    source = {key: source[key] for key in pool}
    measured = {k: info["values"][k] for k in pool}
    best = sorted(pool, key=lambda k: (-measured[k][0].bit_count(), len(source[k]), k))
    parents = [(k, unit(source[k])) for k in best[:2]]
    result = {}
    nominees = set()
    calls = []

    def test(text):
        oid = sha(unit(text))
        calls.append(oid)
        record = ask(text)
        require(measured.setdefault(oid, record) == record, "public disagreement")
        source[oid] = text
        return oid

    for method in METHODS:
        used = set(pool) | {info["initial"]}
        trials = []
        direct = None
        for parent, change, tree in queue(blank, parents, lexical=method == "lexical"):
            k = sha(tree)
            if k in used:
                continue
            used.add(k)
            test(tree[PATH])
            trials.append([k, parent, change.role, change.line, change.shift])
            if measured[k][0] == target:
                direct = k
                nominees.add(k)
                break
            if len(trials) == 8:
                break
        branch = None
        if direct is None:
            keys = [*pool, *(t[0] for t in trials)]
            quality = {
                i: (
                    width - measured[k][0].bit_count(),
                    measured[k][1].bit_count(),
                    len(source[k].encode()),
                    k,
                )
                for i, k in enumerate(keys)
            }
            spec = decide(
                info["columns"],
                width,
                {i: measured[k][0] for i, k in enumerate(keys)},
                quality,
                mode="single",
            )
            if spec:
                cond, a, b = spec
                bodies = {i: source[k] for i, k in enumerate(keys)}
                key = test(render(case, info["columns"], bodies, spec))
                require(measured[key] == [target, 0, False], "incorrect predicted fit")
                branch = [[list(c) for c in cond], a, b, key]
                nominees.add(key)
        result[method] = {"trials": trials, "direct": direct, "branch": branch}
    return {
        "policies": result,
        "calls": calls,
        "outcomes": {k: measured[k] for k in calls},
        "sizes": {k: len(s.encode()) for k, s in source.items()},
        "nominees": sorted(nominees),
    }, source


def public(case, info, engine):
    start = clock()
    times = []
    with engine.session() as (setup, ask):
        setup(case)

        def measured(body):
            launched = clock()
            outcome = ask(body)
            times.append(spent(launched))
            return outcome

        row, _ = plan(case, info, measured)
    return {"plan": row, "times": times, "time": spent(start)}


def replay(case, info, row):
    def lookup(text):
        return row["outcomes"][sha(unit(text))]

    actual, programs = plan(case, info, lookup)
    require(actual == row, "proposal drift")
    return programs


def grade(case, info, engine, row):
    start = clock()
    programs = replay(case, info, row)
    rebuild = spent(start)
    judges = []
    if row["nominees"]:
        for _ in range(2):
            with engine.session("collective_judge.py") as (setup, ask):
                setup({**case, "all": case["public"] + case["gate"]}, "all")
                judges.append({k: ask(programs[k]) for k in row["nominees"]})
        require(judges[0] == judges[1], "unstable grade")
    return {
        "runs": judges,
        "reconstruction": rebuild,
        "reserved": len(case["gate"]),
        "time": spent(start),
    }


def panel(root):
    require(sys.version_info[:2] == (3, 14), "use Python 3.14")
    original = read(ROOT / "results" / "mbpp-public.json.gz")
    require(sha(original) == INPUT, "wrong input observations")
    cases, _ = inventory(root)
    require(sha(cases) == PANEL, "input cohort")
    for case in cases:
        key = str(case["n"])
        info = original["rows"][key]["info"]
        if info["pools"]:
            yield key, case, info


def run(root, output, source=None):
    start = clock()
    stage = "grade" if source else "public"
    cases = list(panel(root))
    prior = read(source) if source else None
    output.mkdir(parents=True, exist_ok=True)
    runtime = (CACHE / "runtime/python-3.14.7-wasi_sdk-24.zip").read_bytes()
    require(sha(runtime) == LOCK["guest"]["sha256"], "guest")
    pin = {
        "input": INPUT,
        "panel": PANEL,
        "code": sha([sha((ROOT / f).read_bytes()) for f in FILES]),
    }
    report = {"pin": pin, "rows": {}}
    if prior:
        require(prior["pin"] == pin, "source or input changed")
        report["public"] = sha(prior)
    counts = Counter()
    with build(runtime) as engine:
        require(engine.version == RUNTIME, "guest version")
        report["setup"] = spent(start)
        for k, case, info in cases:
            dest = output / f"{stage}-{k}.json"
            key = [pin, stage, report.get("public"), k]
            if not dest.exists():
                row = (
                    grade(case, info, engine, prior["rows"][k]["plan"])
                    if prior
                    else public(case, info, engine)
                )
                atomic(dest, [sha([key, row]), row])
            check, row = checkpoint(dest)
            require(sha([key, row]) == check, "checkpoint changed")
            report["rows"][k] = row
            counts.update(
                tasks=1,
                calls=sum(map(len, row["runs"])) if prior else len(row["times"]),
            )
            print(stage, k, dict(counts), flush=True)
    report["total"] = spent(start)
    path = output / f"offset-{stage}.json.gz"
    if not path.exists():
        write(path, report)
    data = read(path)
    require(data["pin"] == pin and data["rows"] == report["rows"], "mismatched output")
    print(sha(data), data["total"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--public", type=Path)
    args = parser.parse_args()
    run(args.root, args.folder, args.public)
