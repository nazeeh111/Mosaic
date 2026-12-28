"""Check static alternatives independently of the printer generator."""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

from .evidence import ROOT, gate, read, require, sha
from .verify_visitors import amount, load, originals

RESULT = ROOT / "results/visitor-bounds.json.gz"


def diagnostic_source():
    # Preserve the oracle's assertions, environment and grading. Record
    # exception classes before the runner truncates its console output.
    source = (ROOT / "oracle.py").read_text()
    needle = '"log": stream.getvalue()[-2400:],'
    require(source.count(needle) == 1, "changed oracle")
    return source.replace(
        needle,
        needle
        + '\n                "exception_types": [detail.splitlines()[-1].split(":",1)[0] for _, detail in result.errors],',
    )


def repeat_errors(root):
    from unittest.mock import patch

    from . import bounds, native
    from .sources import candidates, manifest
    from .study import atomic

    folder = root / "diagnostics"
    folder.mkdir(exist_ok=False)
    script = folder / "oracle.py"
    script.write_text(diagnostic_source())
    result = read(root / "bounds.jsonl")
    start = time.monotonic()
    case = "14248"
    pool = candidates(manifest(), [case])[case]
    with native.checkout(case, tests=True) as repo:
        base, inputs = bounds.build_pool(case, repo, pool)
        trees, _ = bounds.choices(base, inputs, pool)
    require(set(trees) == result["extra"].keys(), "changed programs")
    selected = errors(result)
    plan = {
        "code": sha(script.read_bytes()),
        "input": sha(result),
        "candidates": sorted(selected),
        "preparation": time.monotonic() - start,
    }
    atomic(folder / "plan.json", plan)
    for key in sorted(selected):
        with patch.object(native, "HERE", folder):
            check = bounds.confirm(case, base, trees[key])
        atomic(folder / (key + ".json"), check)


def errors(study):
    return {k for k, v in study["extra"].items() if v["errors"] and not v["build_failure"]}


def pack(root):
    run = read(root / "bounds.jsonl")
    folder = root / "14248"
    pin = read(folder / "identity.json")
    plan = read(root / "diagnostics/plan.json")
    seal = read(folder / "sealed.json")
    require(read(folder / "results.json") == run, "different record")
    require(seal == {k: v["proposals"] for k, v in run["methods"].items()}, "changed seal")
    repeat = {}
    for key, row in run["extra"].items():
        raw = read(folder / ("oracle-" + key + ".json"))
        require(key == raw["tree"] and gate(raw) == row, "candidate measurement")
        if key in plan["candidates"]:
            again = read(root / "diagnostics" / (key + ".json"))
            require(
                all(raw[f] == again[f] for f in ("failed", "errors", "executed", "passed")),
                "changed failures",
            )
            repeat[key] = {**gate(again), "exceptions": again["exception_types"]}
    return {"study": run, "pin": pin, "plan": plan, "repeat": repeat}


def verify(data):
    study, pin, plan, repeat = (data[k] for k in ("study", "pin", "plan", "repeat"))
    source = originals()["14248"]
    require(sha(source) == pin["production"] and sha(pin) == study["identity"], "input identity")
    require(pin["case"]["id"] == study["instance"] == source["instance"], "wrong issue")
    pool = {r["tree"] for r in source["pool"].values() if "tree" in r}
    require(study["submissions"] == study["distinct"] == len(pool) == 10, "originals")
    require(
        study["all_inputs_failed"] and all(not source["gates"][k]["passed"] for k in pool),
        "prior pass",
    )
    require(study["positive"]["passed"] and not study["base"]["passed"], "wrong controls")
    require(all(study[k]["executed"] == 12 for k in ("positive", "base")), "missing controls")
    methods = study["methods"]
    keys = {k: set(m["proposals"]) for k, m in methods.items()}
    require(
        {k: len(v) for k, v in keys.items()} == {"git": 35, "tokens": 255, "lines": 1}, "counts"
    )
    measured = study["extra"]
    require(set.union(*keys.values()) == measured.keys() and len(measured) == 290, "ungraded")
    require(keys["lines"] <= keys["tokens"], "unexpected overlap")
    answer = load()["final-selection"]["answer"]
    require(not (pool | {source["base"], answer}) & measured.keys(), "duplicate candidate")
    for row in measured.values():
        require(row["cpu"] >= 0 and row["seconds"] >= 0 and not row["passed"], "outcome")
        if row["build_failure"]:
            require((row["executed"], row["errors"]) == (0, 1), "build verdict")
        else:
            require(
                row["executed"] == 12 and not row["skipped"] and row["failures"] > 0,
                "unresolved test",
            )
    require(
        sha(study) == plan["input"] and sha(diagnostic_source().encode()) == plan["code"],
        "repeat identity",
    )
    require(set(plan["candidates"]) == errors(study) == repeat.keys(), "unrepeated error")
    for key, r in repeat.items():
        require(
            all(
                measured[key][n] == r[n]
                for n in ("failures", "errors", "skipped", "executed", "passed")
            ),
            "disagreement",
        )
        require(r["exceptions"] == ["TypeError"] * r["errors"], "unexplained error")
    costs = {}
    for name, trees in {**keys, "union": set(measured)}.items():
        rows = [measured[k] for k in sorted(trees)]
        costs[name] = {**amount(rows), "build_failures": sum(r["build_failure"] for r in rows)}
    return {
        **costs,
        "controls": amount([study["base"], study["positive"]]),
        "repeat": amount(list(repeat.values())),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--repeat-errors", type=Path, help="fresh bounds directory for diagnostic reruns"
    )
    p.add_argument("--pack", type=Path, help="completed bounds directory to archive")
    p.add_argument("--file", type=Path, default=RESULT)
    args = p.parse_args()
    if args.repeat_errors:
        repeat_errors(args.repeat_errors.resolve())
        if not args.pack:
            return
    data = pack(args.pack) if args.pack else load(args.file)
    result = verify(data)
    if args.pack:
        payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        require(
            not any(b in payload for b in (b"/Users/", b"/private/", b"/home/", b"API_KEY")),
            "private path",
        )
        with args.file.open("xb") as out:
            out.write(gzip.compress(payload, mtime=0))
        require(data == load(args.file), "archive round trip")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
