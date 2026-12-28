"""Reapply the submitted files and rebuild three Django answers without importing Mosaic."""

from __future__ import annotations

import argparse
import ast
import gzip
import json
import os
import subprocess
import tempfile
import warnings
from collections import Counter
from pathlib import Path

from .verify_recovery import (
    apply,
    environment,
    export,
    files,
    identity,
    put,
    read,
    reconstruct,
    require,
    sha,
    unpack,
    verified,
)

HERE = Path(__file__).resolve().parent


def submit(root, base, delta):
    """Extract only the declared file, even when another path was also changed."""
    (path,) = base
    if not delta:
        return "empty", None
    if len(delta) > 500_000:
        return "oversize", None
    put(root, base)
    # The empty temporary directory is not a Git worktree. Never let a
    # caller's enclosing repository affect path resolution.
    env = {**environment(root), "GIT_CEILING_DIRECTORIES": str(root.parent)}
    outcome = subprocess.run(
        ["git", "apply", "--no-index", "--whitespace=nowarn", "--include=" + path, "-"],
        input=delta,
        cwd=root,
        env=env,
        capture_output=True,
        timeout=30,
        check=False,
    )
    p = root / path
    if outcome.returncode or p.is_symlink() or not p.is_file():
        return "unapplied", None
    value = files(root, base)
    if value == base:
        return "unchanged", None
    return "applied", value


def syntax(data):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return sha(ast.dump(ast.parse(data)))
    except (SyntaxError, ValueError, RecursionError):
        return None


def archive(data, studies):
    pins = {
        **read(HERE / "sources.json")["submissions"],
        **read(HERE / "expansion.json")["submissions"],
    }
    require(len(pins) == 30, "different archives")
    for name, h in sorted(pins.items()):
        raw = verified(data / "pred" / (name + ".jsonl"), h["pred"])
        labels = json.loads(verified(data / "result" / (name + ".json"), h["result"]))
        rows = (
            json.loads(raw)
            if raw.lstrip().startswith(b"[")
            else [json.loads(line) for line in raw.splitlines() if line.strip()]
        )
        for c, t in studies.items():
            index = [x for x in rows if x["instance_id"] == t["id"]]
            ok = t["id"] in labels["resolved"]
            yield c, name, index, ok


def rebuild_pool(data, cases):
    """Reapply the full 30-entry roster. Verify eligible inputs against the sealed measurements."""
    public = json.loads(gzip.decompress((HERE / "results/fresh-search.json.gz").read_bytes()))
    studies = {c: read(HERE / "fresh.json")[c] for c in cases}
    base = {}
    for c, t in studies.items():
        payload = verified(data / "upstream" / (c + ".tar.gz"), t["archive"])
        base[c] = unpack(payload, t["paths"])
        require(identity(base[c]) == public[c]["public"]["base"], "different base")
    results = {c: {} for c in cases}
    sources = {c: {} for c in cases}
    for c, name, entries, success in archive(data, studies):
        row = public[c]["identity"]["pool"][name]
        entry = {"reported_success": success, "eligible": "tree" in row}
        results[c][name] = entry
        if len(entries) != 1:
            require("tree" not in row, "ambiguous eligible input")
            entry["status"] = "not_unique"
            continue
        delta = (entries[0].get("model_patch") or "").encode()
        require((sha(delta) if delta else None) == row["sha256"], "candidate mismatch")
        with tempfile.TemporaryDirectory() as tmp:
            status, value = submit(Path(tmp).resolve(), base[c], delta)
        entry["status"] = status
        if value:
            key = identity(value)
            entry.update(tree=key, syntax=syntax(next(iter(value.values()))))
            if entry["eligible"]:
                require(not success and row["tree"] == key, "original mismatch")
                sources[c][key] = value
        else:
            require(not entry["eligible"], "missing original")
    for c in cases:
        require(set(public[c]["public"]["inputs"]) == sources[c].keys(), "pool changed")
    return base, sources, results


def audit(data, out=None):
    recipes = read(HERE / "fresh-recipes.json")
    base, sources, results = rebuild_pool(data, recipes)
    if out:
        out.mkdir(parents=True, exist_ok=False)
    report = {}
    for c, recipe in recipes.items():
        pool = sources[c]
        answer = reconstruct(base[c], pool, recipe["instructions"])
        difference = export(base[c], answer)
        key = identity(answer)
        require(
            key == recipe["tree"] and key not in pool and sha(difference) == recipe["patch"],
            "answer bytes",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            put(root, base[c])
            apply(root, difference, base[c])
            require(files(root, base[c]) == answer, "Git round trip")
        if out:
            (out / (c + ".patch")).write_bytes(difference)
        parsed = syntax(next(iter(answer.values())))
        require(parsed is not None, "answer not parseable")
        report[c] = {
            "answer": key,
            "patch": sha(difference),
            "syntax": parsed,
            "archives": results[c],
            "identical": [n for n, r in results[c].items() if r.get("tree") == key],
            "same_ast": [n for n, r in results[c].items() if r.get("syntax") == parsed],
        }
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--data", type=Path, default=Path(os.getenv("MOSAIC_BENCH_DATA", HERE.parent / "work"))
    )
    p.add_argument("--out", type=Path)
    p.add_argument("--record", type=Path)
    args = p.parse_args()
    result = audit(args.data.resolve(), args.out)
    if args.record:
        with args.record.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True)
            f.write("\n")
    for c, row in result.items():
        print(
            c,
            row["answer"][:8],
            Counter(x["status"] for x in row["archives"].values()),
            "exact",
            row["identical"],
            "syntax",
            row["same_ast"],
        )


if __name__ == "__main__":
    main()
