"""Test the frozen branch rule on a fresh cohort. No reserve is submitted during search."""

from __future__ import annotations

import argparse
import itertools
import sys
from collections import Counter
from pathlib import Path

from mosaic.call_facts import catalog, facts
from mosaic.switches import decide

from .collective import PATH, base, read, search, unit, write
from .collective_data import LOCK, normalized
from .collective_data import ROOT as CACHE
from .collective_runtime import build, clock, spent
from .evidence import ROOT, require, sha
from .evidence import read as checkpoint
from .mbpp_inputs import PINS, inventory
from .study import atomic
from .switch_study import controls, render

PANEL = "9497a17a4a811a362715d3f57a27231b80318b0afb44962abc8c7f61877ca319"
SEARCHES = ("adaptive", "compose", "evolve", "local")
SWITCHES = ("single", "double", "basic", "one", "constant")
RUNTIME = "wasmtime 52.0.1 (f2806c6e8 2026-12-22)"


def replay(case, submit):
    """The only observations obtained here are public verdict and error masks."""
    width = len(case["public"])
    ok = (1 << width) - 1
    root = base(case)
    start = sha(root)
    owners = {sha(unit(src)): names for src, names in case["variants"].items()}
    programs = {start: root, **{sha(unit(s)): unit(s) for s in case["variants"]}}
    results = {k: submit(x[PATH]) for k, x in programs.items()}
    original = sorted(k for k in owners if results[k][0] != ok and k != start)
    matches = [k for k in owners if results[k][0] == ok]
    initial = {
        "width": width,
        "owners": owners,
        "initial": start,
        "values": results,
        "base_count": case["base_count"],
        "pools": [],
        "probes": {},
        "columns": [],
    }
    if len(original) < 2 or results[start][0] == ok:
        return initial, programs, set(matches)

    columns = catalog([facts(xs) for xs in case["public"]])
    initial["columns"] = [[list(key), mask] for key, mask in columns]
    fallback = controls(case)
    for index, text in fallback.items():
        oid = sha(unit(text))
        initial["probes"][str(index)] = oid
        programs[oid] = unit(text)
        fresh = submit(text)
        require(results.setdefault(oid, fresh) == fresh, "fallback consistency")
    if any(results[k][0] == ok for k in initial["probes"].values()):
        matches.extend(k for k in initial["probes"].values() if results[k][0] == ok)
    simple = {i: results[sha(unit(t))][0] for i, t in fallback.items()}

    def policies(ids, arms):
        draft = {i: programs[oid][PATH] for i, oid in enumerate(ids)}
        pool = {i: results[oid][0] for i, oid in enumerate(ids)}
        quality = {}
        sources = {**draft, **fallback}
        for i, text in sources.items():
            key = sha(unit(text))
            passed, errors, _ = results[key]
            quality[i] = (width - passed.bit_count(), errors.bit_count(), len(text.encode()), key)
        output = {}
        for name in arms:
            spec = decide(
                columns,
                width,
                simple if name == "constant" else pool,
                quality,
                mode=name if name in ("single", "basic") else "double",
                other=simple if name == "one" else None,
            )
            if not spec:
                output[name] = None
                continue
            text = render(case, columns, sources, spec)
            key = sha(unit(text))
            if key not in results:
                programs[key] = unit(text)
                results[key] = submit(text)
            require(results[key] == [ok, 0, False], "unexpected branch outcome")
            matches.append(key)
            terms, a, b = spec
            output[name] = [[list(t) for t in terms], a, b, key]
        return output

    for group_index, group in enumerate([original, *itertools.combinations(original, 2)]):
        keys = list(group)
        row = {"members": keys, "actions": policies(keys, SWITCHES)}
        initial["pools"].append(row)
        if group_index:
            continue
        row["searches"] = {}
        for name in SEARCHES:
            attempt = search(name, start, keys, programs, results, width, submit, case["n"])
            attempt.pop("wall")
            row["searches"][name] = attempt
            if attempt["status"] == "proposed":
                matches.append(attempt["selected"])
        adaptive = row["searches"]["adaptive"]
        if adaptive["status"] == "miss":
            extra = []
            for h in adaptive["trials"]:
                src = programs[h][PATH]
                norm = normalized(src, case["fn"])
                if (
                    norm
                    and len(norm[0]) == len(case["args"])
                    and src.startswith("def " + case["fn"] + "(")
                ):
                    extra.append(h)
            row["augmented"] = keys + extra
            row["again"] = policies(row["augmented"], ("single",))["single"]
    return initial, programs, set(matches)


def public(case, engine):
    start = clock()
    calls = []
    times = []
    with engine.session() as (setup, ask):
        setup(case)

        def submit(text):
            key = sha(unit(text))
            calls.append(key)
            t = clock()
            observation = ask(text)
            times.append(spent(t))
            return observation

        info, programs, nominees = replay(case, submit)
    require(all(sha(t) == k for k, t in programs.items()), "bad source identity")
    return {
        "info": info,
        "calls": calls,
        "times": times,
        "nominees": sorted(nominees),
        "time": spent(start),
    }


def grade(case, engine, saved):
    start = clock()
    calls = []

    def known(text):
        k = sha(unit(text))
        calls.append(k)
        return saved["info"]["values"][k]

    info, programs, nominees = replay(case, known)
    require(
        saved["calls"] == calls and info == saved["info"] and sorted(nominees) == saved["nominees"],
        "replay of nominations",
    )
    reconstruction = spent(start)
    tests = case["public"] + case["gate"]
    runs = []
    if nominees:
        for _ in range(2):
            with engine.session("collective_judge.py") as (setup, ask):
                setup({**case, "all": tests}, "all")
                runs.append({k: ask(programs[k][PATH]) for k in sorted(nominees)})
        require(runs[0] == runs[1], "different repeat")
    return {
        "reserved": len(case["gate"]),
        "runs": runs,
        "reconstruction": reconstruction,
        "time": spent(start),
    }


def run(root, target, original=None):
    start = clock()
    require(sys.version_info[:2] == (3, 14), "use Python 3.14")
    cases, counts = inventory(root)
    require(sha(cases) == PANEL, "other inputs")
    prior = read(original) if original else None
    target.mkdir(parents=True, exist_ok=True)
    stage = "grade" if prior else "public"
    runtime = (CACHE / "runtime/python-3.14.7-wasi_sdk-24.zip").read_bytes()
    require(sha(runtime) == LOCK["guest"]["sha256"], "unrecognized guest")
    files = [
        ROOT / q
        for q in (
            "mbpp_study.py",
            "mbpp_inputs.py",
            "collective.py",
            "collective_data.py",
            "switch_study.py",
            "collective_runtime.py",
            "collective_guest.py",
            "collective_judge.py",
        )
    ]
    files.extend(
        ROOT.parent / "mosaic" / q
        for q in ("call_facts.py", "switches.py", "engine.py", "edits.py", "search.py")
    )
    pin = {
        "data": sha(PINS),
        "panel": PANEL,
        "code": sha([sha(q.read_bytes()) for q in files]),
        "runtime": RUNTIME,
    }
    report = {"pin": pin, "counts": counts, "rows": {}}
    if prior:
        require(prior["pin"] == pin and prior["counts"] == counts, "public identity")
        report["public"] = sha(prior)
    totals = Counter()
    with build(runtime) as engine:
        require(engine.version == RUNTIME, "different guest")
        report["setup"] = spent(start)
        for case in cases:
            key = str(case["n"])
            dest = target / (stage + "-" + key + ".json")
            identity = [pin, stage, report.get("public"), key]
            if not dest.is_file():
                row = grade(case, engine, prior["rows"][key]) if prior else public(case, engine)
                atomic(dest, [sha([identity, row]), row])
            check, r = checkpoint(dest)
            require(check == sha([identity, r]), "changed checkpoint")
            report["rows"][key] = r
            totals.update(
                tasks=1, programs=len((r["runs"] or [{}])[0]) if prior else len(r["calls"])
            )
            print(stage, key, dict(totals), flush=True)
    report["total"] = spent(start)
    path = target / f"mbpp-{stage}.json.gz"
    if not path.exists():
        write(path, report)
    saved = read(path)
    require(saved["pin"] == pin and saved["rows"] == report["rows"], "different report")
    print(stage, sha(saved), saved["total"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--public", type=Path)
    args = p.parse_args()
    run(args.inputs, args.folder, args.public)
