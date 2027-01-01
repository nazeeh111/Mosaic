"""Test every local bound from the original and expanded failed pools, inside WASI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .collective import PATH
from .collective_data import LOCK
from .collective_data import ROOT as CACHE
from .collective_runtime import build, clock, spent
from .evidence import read, require, sha
from .mbpp_study import RUNTIME
from .study import atomic
from .verify_choice import candidates
from .verify_collective import accounting, load, natural
from .verify_mbpp import PUBLIC as INPUT
from .verify_offsets import PUBLIC as OFFSETS


def verify(data, grade=None):
    source = load(INPUT)
    require(
        sha(source) == data["input"] and sha(load(OFFSETS)) == data["offsets"], "different inputs"
    )
    keys = {k for k, v in source["rows"].items() if v["info"]["pools"]}
    require(keys == data["rows"].keys() and len(keys) == 63, "different roster")
    counts = {"tasks": 63, "eligible": 0, "queries": 0, "public": 0}
    if grade:
        require(grade["public"] == sha(data) and grade["rows"].keys() == keys, "wrong nominations")
        counts.update(accepted=0, grade_calls=0)
    for record in (data, grade):
        if record:
            accounting(
                record["total"], [record["setup"], *(r["time"] for r in record["rows"].values())]
            )
    for k, row in data["rows"].items():
        width = source["rows"][k]["info"]["width"]
        full = 2**width - 1
        ids = row["options"]
        require(
            not row["original"] and len(ids) == len(set(ids)) and set(ids) == row["values"].keys(),
            "options",
        )
        for oid, (mask, errors, invalid) in row["values"].items():
            require(
                len(oid) == 64
                and all(c in "0123456789abcdef" for c in oid)
                and natural(mask)
                and natural(errors)
                and not mask & errors
                and mask | errors <= full
                and type(invalid) is bool
                and (not invalid or mask == errors == 0),
                "bad public checks",
            )
        pick = next((q for q in ids if row["values"][q][0] == full), None)
        require(pick == row["first"], "wrong nominee")
        counts["eligible"] += bool(ids)
        counts["queries"] += len(ids)
        counts["public"] += bool(pick)
        if grade:
            verdict = grade["rows"][k]
            runs = verdict["runs"]
            require(len(runs) == 2 * bool(pick) and verdict["first"] == pick, "repeat count")
            if pick:
                all_checks = 2 ** (width + verdict["reserve"]) - 1
                require(
                    runs[0] == runs[1] and runs[0] & full == full and runs[0] <= all_checks,
                    "unstable result",
                )
                counts["grade_calls"] += 2
                counts["accepted"] += int(runs[0] == all_checks)
    return counts


def run(directory, out, prior=None):
    require(not out.exists(), "choose a new output")
    start = clock()
    panel = list(candidates(directory, True))
    runtime = (CACHE / "runtime/python-3.14.7-wasi_sdk-24.zip").read_bytes()
    require(sha(runtime) == LOCK["guest"]["sha256"], "guest archive")
    data = {"input": sha(load(INPUT)), "offsets": sha(load(OFFSETS)), "rows": {}}
    if prior:
        verify(prior)
        data["public"] = sha(prior)
    with build(runtime) as engine:
        require(engine.version == RUNTIME, "wrong guest")
        data["setup"] = spent(start)
        for k, c, sets in panel:
            t = clock()
            programs = sets["expanded"]
            require(not sets["original"], "unexpected original candidate")
            if prior:
                existing = prior["rows"][k]
                require(existing["options"] == list(programs), "changed proposals")
                pick = existing["first"]
                runs = []
                if pick:
                    for _ in range(2):
                        with engine.session("collective_judge.py") as (setup, ask):
                            setup({**c, "all": c["public"] + c["gate"]}, "all")
                            runs.append(ask(programs[pick][PATH]))
                row = {"first": pick, "runs": runs, "reserve": len(c["gate"])}
            else:
                full = 2 ** len(c["public"]) - 1
                results = {}
                if programs:
                    with engine.session() as (setup, ask):
                        setup(c)
                        results = {q: ask(tree[PATH]) for q, tree in programs.items()}
                row = {
                    "original": [],
                    "options": list(programs),
                    "values": results,
                    "first": next((q for q, v in results.items() if v[0] == full), None),
                }
            data["rows"][k] = {**row, "time": spent(t)}
            if programs:
                print(k, len(programs), row["first"], flush=True)
    data["total"] = spent(start)
    summary = verify(prior, data) if prior else verify(data)
    atomic(out, data)
    print(sha(data), summary, data["total"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--public", type=Path)
    cli.add_argument("--verify", action="store_true")
    a = cli.parse_args()
    first = read(a.public) if a.public else None
    if a.verify:
        record = read(a.destination)
        print(json.dumps(verify(first, record) if first else verify(record), indent=2))
    else:
        run(a.directory, a.destination, first)
