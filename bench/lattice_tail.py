"""Recover from the discarded proposals of eleven unsuccessful searches."""

from __future__ import annotations

import argparse
from pathlib import Path

from .collective import DATA_ID, read, write
from .collective_data import inventory, normalized
from .collective_runtime import build, clock, spent
from .evidence import ROOT, require, sha
from .evidence import read as checkpoint
from .lattice_archive import check, cohorts
from .lattice_inputs import FILES, GUEST
from .lattice_study import INPUTS, grade, search
from .study import atomic


def observe(engine, case, record, bodies, previous):
    start = clock()
    columns = {}
    rejected = []
    with engine.session(GUEST.name) as (setup, request):
        setup(case)
        shape = request(None)
        require(shape == previous["shape"], "reference drift")
        for key, text in bodies.items():
            result, signs = request(text)
            require(record["values"][int(key)] == result, "changed program behavior")
            if key in previous["columns"]:
                require(previous["columns"][key] == signs, "inconsistent direction")
            if signs is not None:
                alias = normalized(text, case["fn"])
                if (
                    not alias
                    or alias[0] != case["args"]
                    or not text.startswith(f"def {case['fn']}(")
                ):
                    signs = None
                    rejected.append(key)
            columns[key] = signs
    return {"columns": columns, "shape": shape, "rejected": rejected, "time": spent(start)}


def run(materialized, folder, public=None):
    start = clock()
    folder.mkdir(exist_ok=True, parents=True)
    cases, _, blob = inventory()
    data = read(INPUTS)
    costs = checkpoint(materialized / "costs.json")
    files = [sha(path.read_bytes()) for path in FILES]
    require(
        sha(cases) == data["archive"] == DATA_ID and data["public"] == files == costs["public"],
        "source identity",
    )
    require(data["probe"] == sha(GUEST.read_bytes()), "probe drift")
    roster = {c["n"]: c for c in cases}
    stage = "grade" if public else "search"
    prior = read(public) if public else None
    scripts = [
        "lattice_archive.py",
        "lattice_study.py",
        "lattice_tail.py",
        "lattice_agreement.py",
        "collective_guest.py",
        "collective_judge.py",
        "../mosaic/lattice.py",
    ]
    pin = {
        "inputs": sha(data),
        "code": sha([sha((ROOT / p).read_bytes()) for p in scripts]),
        "search": sha(prior) if prior else None,
    }
    if prior:
        require(prior["pin"] == {**pin, "search": None}, "changed search")
    rows = {}
    report = {"rows": rows, "pin": pin, "source_cost": costs}
    with build(blob) as engine:
        require(engine.version == data["runtime"], "WASI version")
        report["setup"] = spent(start)
        for file in FILES:
            for record in read(file)["cases"]:
                groups = cohorts(record)
                if not groups:
                    continue
                n = record["id"]
                key = str(n)
                case = roster[n]
                source = read(materialized / f"case-{n}.json.gz")
                check(record, source["sources"])
                require(costs["cases"][key] == source["time"], "source time")
                p = folder / f"tail-{stage}-{n}.json"
                if not p.exists():
                    texts = source["sources"]
                    case = {**case, "variants": dict.fromkeys(texts.values())}
                    row = {**record, "pools": list(groups.values())}
                    if prior:
                        base = prior["rows"][key]
                        result = grade(case, row, base["obs"], engine, base["result"])
                    else:
                        obs = observe(engine, case, record, texts, data["rows"][key])
                        result = {
                            "ids": list(groups),
                            "obs": obs,
                            "result": search(case, row, obs, engine),
                        }
                    atomic(p, [sha([pin, n, result]), result])
                stamp, item = checkpoint(p)
                require(stamp == sha([pin, n, item]), "unrelated checkpoint")
                rows[key] = item
                print(
                    stage,
                    n,
                    len(groups),
                    len(item.get("result", {}).get("measured", {})),
                    flush=True,
                )
    require(rows.keys() == costs["cases"].keys(), "partial replay")
    report["time"] = spent(start)
    target = folder / f"lattice-tail-{stage}.json.gz"
    if not target.exists():
        write(target, report)
    require(read(target)["rows"] == rows, "stale output")
    print(sha(read(target)), read(target)["time"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--public", type=Path)
    args = parser.parse_args()
    run(args.sources, args.folder, args.public)
