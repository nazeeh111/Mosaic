"""Replay public observations and record comparisons without exposing any outputs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .collective import DATA_ID, PATH, read, write
from .collective_data import inventory
from .collective_runtime import build, clock, spent
from .evidence import ROOT, require, sha
from .study import atomic
from .verify_collective import groups

FILES = [
    ROOT / "results" / f"collective-{phase}-public.json.gz" for phase in ("development", "transfer")
]
GUEST = ROOT / "lattice_guest.py"


def bodies(case):
    return {sha({PATH: text}): text for text in case["variants"]}


def run(dest):
    start = clock()
    dest.mkdir(parents=True, exist_ok=True)
    cases, _, blob = inventory()
    require(sha(cases) == DATA_ID, "different source corpus")
    roster = {r["n"]: r for r in cases}
    rows = {}
    result = {
        "archive": DATA_ID,
        "public": [sha(path.read_bytes()) for path in FILES],
        "probe": sha(GUEST.read_bytes()),
        "rows": rows,
    }
    with build(blob) as engine:
        result["runtime"] = engine.version
        result["setup"] = spent(start)
        for path in FILES:
            prior = read(path)
            require(prior["panel"]["runtime"] == engine.version, "WASI version")
            for row in prior["cases"]:
                n = row["id"]
                case = roster[n]
                texts = bodies(case)
                groups(row, prior["panel"]["teams"].values())
                payload = dest / f"input-{n}.json"
                pin = [DATA_ID, result["probe"], n, result["public"]]
                if not payload.exists():
                    t = clock()
                    tests = {}
                    with engine.session(GUEST.name) as (setup, request):
                        setup(case)
                        shapes = request(None)
                        for index, _ in row["inputs"]:
                            observed, order = request(texts[row["keys"][index]])
                            require(observed == row["values"][index], "public outcomes changed")
                            tests[str(index)] = order
                    obs = {"shape": shapes, "columns": tests, "time": spent(t)}
                    atomic(payload, [sha([pin, obs]), obs])
                from .evidence import read as checkpoint

                code, obs = checkpoint(payload)
                require(sha([pin, obs]) == code, "stale measurement")
                rows[str(n)] = obs
                print(
                    n,
                    len(rows),
                    len(texts),
                    sum(v is not None for v in obs["columns"].values()),
                    flush=True,
                )
    require(
        result["probe"] == sha(GUEST.read_bytes()) and len(rows) == len(cases) == 68, "incomplete"
    )
    result["time"] = spent(start)
    out = dest / "lattice-inputs.json.gz"
    if not out.exists():
        write(out, result)
    require(read(out)["rows"] == rows, "archive drift")
    print(sha(read(out)), read(out)["time"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    require(sys.version_info[:3] == (3, 14, 7), "CPython 3.14.7 required")
    run(p.parse_args().dest)
