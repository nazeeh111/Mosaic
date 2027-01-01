"""Rebuild 22 source pools and count applicable rules. Never import an archived module."""

from __future__ import annotations

import argparse
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

from mosaic.edits import Space

from .evidence import ROOT, read, require, sha
from .sources import CASES, DATA, build_pool, candidates, manifest, prepare, read_predictions

REPORT = ROOT / "results" / "composition-scope.json"


def inspect_pool(case, task, rows):
    archive = DATA / "upstream" / f"{case}.tar.gz"
    require(sha(archive.read_bytes()) == task["archive"], "repository changed")
    with tempfile.TemporaryDirectory(prefix="source-") as tmp, tarfile.open(archive) as tar:
        root = Path(tmp)
        for entry in tar:
            filename = "/".join(entry.name.split("/")[1:])
            if filename in CASES[case] and entry.isfile():
                target = root / filename
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_bytes(tar.extractfile(entry).read())
        base, versions = build_pool(case, root, rows)
    unique = list({sha(tree): tree for tree in versions.values()}.values())
    space = Space(base, unique, compose=True, composition_version=4)
    return {
        "inputs": len(versions),
        "unique": len(unique),
        "pool": sha(versions),
        "rules": dict(Counter(v["kind"] for v in space.compositions.values())),
    }


def verify(record):
    require(
        set(record) == set(CASES)
        and sha(record) == "86a5a7cd929608fc3ecc032cd7ddd6b70a2c73b25aa06408dc00f8807e3dde11",
        "scope roster",
    )
    return {
        "tasks": len(record),
        "inputs": sum(q["inputs"] for q in record.values()),
        "unique": sum(q["unique"] for q in record.values()),
        "possible": {k: q["rules"] for k, q in record.items() if q["rules"]},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rebuild", action="store_true")
    p.add_argument(
        "--fetch", action="store_true", help="download missing pinned archives and predictions"
    )
    args = p.parse_args()
    expected = read(REPORT)
    print(verify(expected))
    pin = manifest(expanded=True)
    if args.fetch:
        for name, *_ in read_predictions(pin, download=True):
            print(name, "verified", flush=True)
        for key in CASES:
            prepare(pin, key)
    if args.rebuild:
        groups = candidates(pin, list(CASES))
        for key, rows in groups.items():
            require(
                inspect_pool(key, pin["tasks"][key], rows) == expected[key],
                f"programs changed for {key}",
            )
            print(key, "matched", flush=True)
