"""Verify the public issue pool without executing any submitted programs."""

from __future__ import annotations

import argparse
import json
import tarfile
from collections import Counter

from .evidence import require, sha
from .fallback import discover, proposals
from .sources import CASES, DATA, apply, candidates, manifest, read_predictions, source
from .study import patch

CASE = "14534"
LOCK = manifest(expanded=True)


def pool(issue, records):
    entry = LOCK["tasks"][issue]
    path = DATA / "upstream" / f"{issue}.tar.gz"
    uri = f"https://codeload.github.com/{entry['repo']}/tar.gz/{entry['base']}"
    source(uri, entry["archive"], path)
    base = {}
    with tarfile.open(path, "r|gz") as archive:
        for member in archive:
            name = member.name.partition("/")[2]
            if name in CASES[issue] and member.isfile():
                base[name] = archive.extractfile(member).read().decode()
            if base.keys() == set(CASES[issue]):
                break
    require(base.keys() == set(CASES[issue]), "incomplete base")
    applied, inputs = {}, {}
    for row in records.values():
        if "patch" not in row:
            continue
        text = row.pop("patch")
        try:
            if row["sha256"] not in applied:
                applied[row["sha256"]] = apply(base, text)
        except ValueError:
            row["exclusion"] = "unapplied"
            continue
        tree = applied[row["sha256"]]
        row["tree"] = sha(tree)
        inputs[row["tree"]] = tree
    return base, inputs


def load():
    records = candidates(LOCK, [CASE])[CASE]
    base, inputs = pool(CASE, records)
    return base, inputs, records


def screen():
    groups = candidates(LOCK, CASES)
    summary = {}
    for issue, records in groups.items():
        base, inputs = pool(issue, records)
        options = list(discover(base, inputs))
        summary[issue] = {
            "base": sha(base),
            "manifest": sha(records),
            "inputs": list(inputs),
            "archive": Counter(row.get("exclusion", "applied") for row in records.values()),
            "candidates": [sha(t) for t, _ in options],
            "retained": [sha(t) for t, _ in proposals(base, inputs)] if options else [],
        }
        print(issue, len(inputs), len(options), len(summary[issue]["retained"]), flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="download missing public submission archives"
    )
    parser.add_argument(
        "--screen", action="store_true", help="apply the same syntax filter to all 22 issues"
    )
    parser.add_argument("--export", type=str, help="write the nominated patch for review")
    args = parser.parse_args()
    if args.fetch:
        for name, *_ in read_predictions(LOCK, download=True):
            print(name, flush=True)
    if args.screen:
        print(json.dumps(screen(), sort_keys=True))
    else:
        base, inputs, roster = load()
        for tree, evidence in proposals(base, inputs):
            out = patch(base, tree)
            require(apply(base, out.decode()) == tree, "exported patch mismatch")
            print(json.dumps({"tree": sha(tree), "patch": sha(out), **evidence}))
            print(out.decode())
            if args.export:
                with open(args.export, "xb") as f:
                    f.write(out)
