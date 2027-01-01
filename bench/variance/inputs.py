"""Read the pinned public sample as data. Strip all evaluation fields before selection."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from pathlib import Path

from ..evidence import read, require, sha
from ..sources import source
from ..verify_fresh import read_gz

REV = "e9a92236c2b92fa7bd2ac3a723c666c14a5abdaf"
BASE = "https://raw.githubusercontent.com/miladshabanii/coding-agent-variance/" + REV + "/"
PINS = read(Path(__file__).with_name("pins.json"))
PANELS = tuple(PINS)


def rows(root, panel, name, fetch=False):
    file = next(key for key in PINS[panel] if key.endswith("/" + name))
    p = root / name
    if not fetch:
        require(p.exists(), "missing source " + name)
    data = source(BASE + file, PINS[panel][file], p)
    if name.endswith(".gz"):
        data = gzip.decompress(data)
    if ".csv" in name:
        return list(csv.DictReader(io.StringIO(data.decode())))
    return list(map(json.loads, data.splitlines()))


def blind(items):
    stripped = []
    seen = set()
    for q in items:
        patches = [c["patch"] for c in q["candidates"]]
        require(
            q["id"] not in seen
            and 1 <= len(patches) <= 5
            and len(set(patches)) == len(patches)
            and all(p.strip() for p in patches),
            "candidate roster",
        )
        seen.add(q["id"])
        # No label order, multiplicities, identities, model names, clocks, token
        # counts or verdicts are included in a ranking request.
        texts = sorted(patches, key=lambda s: sha(s.encode()))
        stripped.append(
            {
                "key": sha(q["id"]),
                "task": sha(q["instance_id"]),
                "issue": q["issue"],
                "patches": texts,
            }
        )
    return sorted(stripped, key=lambda r: r["key"])


def prepare(root, panel, fetch=False):
    folder = root if panel == PANELS[0] else root / "other"
    if fetch:
        for key in PINS[panel]:
            rows(folder, panel, Path(key).name, fetch=True)
    batch = blind(rows(folder, panel, panel + ".items.jsonl.gz"))
    path = root / (panel + "-blind.json.gz")
    if not path.exists():
        # Private benchmark input. Never copy candidate patches to public results.
        with path.open("xb") as out:
            out.write(gzip.compress(json.dumps(batch, separators=(",", ":")).encode(), mtime=0))
    require(read_gz(path) == batch, "changed input")
    print(panel, len(batch), len({q["task"] for q in batch}), sha(batch))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    for panel in PANELS:
        prepare(a.root, panel, a.fetch)
