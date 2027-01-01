"""Fit one branch on old failures. Execute real proposals only inside the pinned guest."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from mosaic.call_facts import catalog, facts
from mosaic.switches import decide, guard

from .collective import DATA_ID, read, unit, write
from .collective_data import inventory, normalized
from .collective_runtime import build, clock, spent
from .evidence import ROOT, require, sha
from .evidence import read as checkpoint
from .lattice_archive import check, cohorts
from .lattice_inputs import FILES
from .study import atomic

MODES = ("double", "single", "basic", "one", "constant", "originals")
CODE = [
    "switch_study.py",
    "collective_guest.py",
    "collective_judge.py",
    "collective_data.py",
    "lattice_archive.py",
    "../mosaic/call_facts.py",
    "../mosaic/switches.py",
]


def inputs(folder, row, case):
    n = case["n"]
    programs = read(folder / f"case-{n}.json.gz")["sources"]
    check(row, programs)
    require(len(case["public"]) == row["width"], "different public width")
    accepted = {}
    for i, src in programs.items():
        canonical = normalized(src, case["fn"])
        if canonical and canonical[0] == case["args"] and src.startswith("def " + case["fn"] + "("):
            # Keep the exact measured tree, even if it is not in canonical format.
            accepted[int(i)] = src
    return accepted


def controls(case):
    name = case["fn"]
    args = case["args"]
    candidates = ["None", "False", "True", "0", "1", "-1", "[]", "()", "{}", "''", *args]
    return {
        -(i + 1): f"def {name}({', '.join(args)}):\n    return {value}\n"
        for i, value in enumerate(candidates)
    }


def render(case, columns, sources, policy):
    terms, a, b = policy
    name = case["fn"]
    params = case["args"]
    args = ", ".join(params)
    require(
        not {"set", "sorted", "list", "all", "any", "len", "__yes", "__no"}.intersection(
            [name, *params]
        ),
        "guard names",
    )

    def helper(source, role):
        prefix = f"def {name}("
        require(source.startswith(prefix), "source header")
        return f"def {role}(" + source[len(prefix) :]

    condition = guard(columns, terms, params)
    code = (
        helper(sources[a], "__yes") + "\n" + helper(sources[b], "__no") + "\n"
        f"def {name}({args}):\n"
        f"    if {condition}:\n        return __yes({args})\n"
        f"    return __no({args})\n"
    )
    compile(code, "candidate.py", "exec")
    return code


def plan(case, row, programs, baseline):
    w = row["width"]
    columns = catalog([facts(x) for x in case["public"]])
    sources = {**programs, **controls(case)}
    measured = {i: row["values"][i] for i in programs}
    measured.update({int(k): v for k, v in baseline.items()})
    scores = {i: v[0] for i, v in measured.items()}
    quality = {
        i: (w - v[0].bit_count(), v[1].bit_count(), len(sources[i].encode()), sha(unit(sources[i])))
        for i, v in measured.items()
    }
    simple = {i: scores[i] for i in sources if i < 0}
    compiled = {}
    selected = {}
    for idx, owners in cohorts(row).items():
        tried = {i: scores[i] for i in owners if i in programs}
        original = {i: tried[i] for i in row["pools"][idx] if i in tried}
        choices = {}
        for mode in MODES:
            pool = {"constant": simple, "originals": original}.get(mode, tried)
            options = simple if mode == "one" else None
            spec = decide(
                columns,
                w,
                pool,
                quality,
                mode if mode in ("single", "basic") else "double",
                other=options,
            )
            if spec is None:
                choices[mode] = None
                continue
            code = render(case, columns, sources, spec)
            h = sha(code.encode())
            require(compiled.setdefault(h, code) == code, "candidate collision")
            terms, a, b = spec
            choices[mode] = [[list(t) for t in terms], a, b, h]
        selected[str(idx)] = choices
    return {
        "columns": [[list(key), mask] for key, mask in columns],
        "quality": {str(i): list(v) for i, v in quality.items()},
        "simple": baseline,
        "choices": selected,
    }, compiled


def search(case, row, programs, engine):
    start = clock()
    with engine.session() as (setup, run):
        setup(case)
        simple = {str(i): run(text) for i, text in controls(case).items()}
        timer = clock()
        info, compiled = plan(case, row, programs, simple)
        planning = spent(timer)
        public = {k: run(text) for k, text in compiled.items()}
    require(
        all(v == [(1 << row["width"]) - 1, 0, False] for v in public.values()),
        "public prediction mismatch",
    )
    return {"plan": info, "public": public, "planning": planning, "time": spent(start)}


def grade(case, row, programs, engine, saved):
    start = clock()
    decisions, compiled = plan(case, row, programs, saved["plan"]["simple"])
    require(
        decisions == saved["plan"] and compiled.keys() == saved["public"].keys(), "changed search"
    )
    results = []
    if compiled:
        full = {**case, "all": case["public"] + case["gate"]}
        for _ in range(2):
            with engine.session("collective_judge.py") as (setup, run):
                setup(full, "all")
                results.append({k: run(src) for k, src in sorted(compiled.items())})
        require(results[0] == results[1], "grade changed")
    return {"reserved": len(case["gate"]), "runs": results, "time": spent(start)}


def study(folder, target, public=None):
    start = clock()
    require(sys.version_info[:2] == (3, 14), "use CPython 3.14")
    cases, _, blob = inventory()
    require(sha(cases) == DATA_ID, "archive changed")
    roster = {c["n"]: c for c in cases}
    target.mkdir(exist_ok=True, parents=True)
    frozen = read(public) if public else None
    name = "grade" if public else "search"
    pin = {
        "roster": DATA_ID,
        "sources": [sha(f.read_bytes()) for f in FILES],
        "code": sha([sha((ROOT / f).read_bytes()) for f in CODE]),
    }
    report = {"pin": pin, "rows": {}}
    if frozen:
        require(frozen["pin"] == pin, "new solver")
        report["search"] = sha(frozen)
    counts = Counter()
    with build(blob) as engine:
        report["runtime"] = engine.version
        report["setup"] = spent(start)
        for f in FILES:
            archive = read(f)
            require(archive["panel"]["runtime"] == engine.version, "runtime changed")
            for row in archive["cases"]:
                if not (groups := cohorts(row)):
                    continue
                key = str(row["id"])
                case = roster[row["id"]]
                file = target / f"{name}-{key}.json"
                sig = [pin, key, report.get("search")]
                if not file.exists():
                    sources = inputs(folder, row, case)
                    r = (
                        grade(case, row, sources, engine, frozen["rows"][key])
                        if frozen
                        else search(case, row, sources, engine)
                    )
                    atomic(file, [sha([sig, r]), r])
                stamp, r = checkpoint(file)
                require(stamp == sha([sig, r]), "stale checkpoint")
                report["rows"][key] = r
                counts.update(
                    groups=len(groups),
                    programs=len(r["public"]) if not frozen else len((r["runs"] or [{}])[0]),
                )
                print(name, key, dict(counts), flush=True)
    require(counts["groups"] == 955, "cohort")
    report["total"] = spent(start)
    file = target / ("switch-" + name + ".json.gz")
    if not file.exists():
        write(file, report)
    saved = read(file)
    require(saved["pin"] == pin and saved["rows"] == report["rows"], "different result")
    print(name, sha(saved), saved["total"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--public", type=Path)
    ns = p.parse_args()
    study(ns.sources, ns.folder, ns.public)
