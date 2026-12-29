"""After search, check edit attribution and compare against excluded archive files as data."""

from __future__ import annotations

import argparse
import ast
import re
import tempfile
from pathlib import Path

from mosaic.diagnosis import contributors
from mosaic.edits import Space, edits
from mosaic.workspace import digest, git

from .evidence import require
from .independent_pool import clock, elapsed, put
from .independent_pool_inputs import roster
from .independent_pool_verify import load, verify
from .sources import manifest, read_predictions


def syntax(text):
    try:
        return digest(ast.dump(ast.parse(text)))
    except (SyntaxError, ValueError, RecursionError):
        return None


def apply_file(base, raw, partial):
    (path,) = base
    with tempfile.TemporaryDirectory(prefix="pytest-match-") as tmp:
        root = Path(tmp)
        p = root / path
        p.parent.mkdir(parents=True)
        p.write_bytes(base[path].encode())
        git(
            root,
            "apply",
            "--no-index",
            "--whitespace=nowarn",
            *(["--include=" + path] if partial else []),
            "-",
            data=raw,
        )
        if p.is_symlink() or not p.is_file():
            raise ValueError("unsupported entry")
        return {path: p.read_bytes().decode()}


def cover(base, versions, tree):
    """Cover the raw diff in Mosaic's edit coordinates. A new operation can be outside them."""
    (path,) = base
    space = Space(base, list(versions.values()), expand=False)
    raw = {edit: b for b, edit in space.items.items()}
    changes = list(edits(path, base[path], tree[path]))
    if not all(e in raw for e in changes):
        return None
    origins = {
        str(raw[e]): [k for k, m in zip(versions, space.originals, strict=True) if raw[e] & m]
        for e in changes
    }
    return {"origins": origins, "cover": contributors(origins)}


def compare(public, patches):
    start = clock()
    entries = roster()
    report = {}
    for n, case in entries.items():
        record = public["cases"][n]
        require(digest(case) == record["case"], "different archive")
        selected = {}
        for d in record["decisions"].values():
            choice = d["selected"]
            if d["public"] and choice not in selected:
                raw = (patches / f"{n}-{choice}.patch").read_bytes()
                require(digest(raw) == d["patch"], "changed Git patch")
                tree = apply_file(case["base"], raw, False)
                require(digest(tree) == choice, "different nominee")
                selected[choice] = {
                    "syntax": syntax(next(iter(tree.values()))),
                    "raw": cover(case["base"], case["inputs"], tree),
                }
        report[n] = {"selected": selected, "files": {}}
    for name, rows, counts, labels in read_predictions(manifest(expanded=True)):
        for n, case in entries.items():
            (path,) = case["base"]
            key = f"pytest-dev__pytest-{n}"
            val = rows.get(key)
            row = report[n]["files"][name] = {"reported": key in labels["resolved"]}
            if not val or counts[key] != 1 or len(val) > 2_000_000:
                row["exclude"] = "missing"
            elif path not in re.findall(r"^(?:--- a/|\+\+\+ b/)([^\t\n]+)", val, re.MULTILINE):
                row["exclude"] = "other path"
            else:
                try:
                    tree = apply_file(case["base"], val.encode(), True)
                except ValueError:
                    row["exclude"] = "unapplied"
                    continue
                row.update(tree=digest(tree), syntax=syntax(tree[path]))
                require(
                    case["pool"][name].get("tree", row["tree"]) == row["tree"], "different original"
                )
    return {"cases": report, "total": elapsed(start)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("public", type=Path)
    p.add_argument("patches", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    archive = load(args.public)
    verify(archive)
    result = compare(archive, args.patches)
    put(args.dest, {"public": digest(args.public.read_bytes()), **result})
    print(result["total"])
