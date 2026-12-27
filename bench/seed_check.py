"""Matched interpreter-seed diagnostic on SymPy 15809. Never feeds the search."""

from __future__ import annotations

import json
import os
import resource
import subprocess
import time
from collections import Counter

from mosaic.workspace import digest

from .evidence import read, save
from .expanded_challenge import SCRIPT
from .native import apply_bytes, checkout, python, upstream_diff
from .native import read as tree
from .sources import DATA
from .study import atomic

CASE = "15809"


def evaluate(root, seed):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    proc = subprocess.run(
        [python(CASE), "-sSB", SCRIPT, CASE, root, DATA / "deps"],
        cwd=root,
        capture_output=True,
        env={
            "PATH": os.defpath,
            "LANG": "C",
            "HOME": str(root),
            "TZ": "UTC",
            "PYTHONHASHSEED": str(seed),
        },
        timeout=300,
        check=False,
    )
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    seconds = time.monotonic() - start
    if proc.returncode:
        raise ValueError(proc.stderr[-500:])
    return {
        "rows": json.loads(proc.stdout),
        "cpu": after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
        "seconds": seconds,
    }


def compare(a, b):
    return dict(Counter(x[0] for x, y in zip(a, b, strict=True) if x != y))


def main():
    out = DATA / "seed-check"
    out.mkdir(exist_ok=True)
    prev = DATA / "expanded-check" / CASE
    pin = read(prev / "pin.json")
    key = pin["ids"]["recovered"]
    delta = (DATA / "expansion" / CASE / "expanded" / (key + ".patch")).read_bytes()
    if (
        digest(SCRIPT.read_bytes()) != pin["fixture"]
        or digest(delta) != read(prev / "recovered.json")["patch"]
    ):
        raise ValueError("changed check or patch")
    res = {}
    for name, change in [("upstream", upstream_diff(CASE, False)), ("recovered", delta)]:
        with checkout(CASE, tests=False) as root:
            apply_bytes(root, change)
            origin = digest(tree(root, CASE))
            if name == "recovered" and origin != key:
                raise ValueError("wrong source")
            for seed in range(6):
                cache = out / f"{name}-{seed}.json"
                ident = {"seed": seed, "name": name, "tree": origin, "fixture": pin["fixture"]}
                if cache.exists():
                    data = read(cache)
                    if data["identity"] != ident:
                        raise ValueError("changed input")
                else:
                    data = {"identity": ident, **evaluate(root, seed)}
                    if digest(tree(root, CASE)) != origin:
                        raise ValueError("checker changed source")
                    atomic(cache, data)
                res[name, seed] = data
                print(name, seed, digest(data["rows"])[:12], flush=True)
    rows = []
    for (name, seed), record in res.items():
        values = record["rows"]
        rows.append(
            {
                **record["identity"],
                "cpu": record["cpu"],
                "seconds": record["seconds"],
                "observations": digest(values),
                "count": len(values),
                "matched": compare(res["upstream", seed]["rows"], values),
                "vs_seed_zero": compare(res["upstream", 0]["rows"], values),
            }
        )
    save(out / "summary.json", rows)


if __name__ == "__main__":
    main()
