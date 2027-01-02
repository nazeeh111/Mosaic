"""Post-grade reference comparisons. This module is never imported by search."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from .collective_runtime import clock, spent
from .evidence import ROOT, read, require, sha
from .pcrr_checkout import selected, unpack
from .pcrr_controls import controls, roster
from .pcrr_decisions import cost, persist
from .pcrr_gate import FROZEN, LOCK, apply_delta, jobs, source
from .pcrr_sources import SPLITS
from .sources import apply
from .study import atomic, patch

PROBE = ROOT / "pcrr_behavior_probe.py"
PICKS = [
    a
    for a in FROZEN["assignments"]
    if a["methods"]["cuts"]["answer"] and not a["methods"]["structure"]["answer"]
]
KEYS = sorted({a["case"] for a in PICKS})
require(len(PICKS) == 4 and len(KEYS) == 3, "behavior cohort")


def references(folder):
    """Read only the three reference repairs, after the decisions have been published."""
    import duckdb

    tasks = roster(folder / "data")
    output = {}
    for key in KEYS:
        (label,) = set(tasks[key]["split"].values())
        path = folder / (label.lower() + ".parquet")
        require(sha(path.read_bytes()) == SPLITS[label][1], "reference archive")
        con = duckdb.connect(
            config={
                "threads": 1,
                "autoinstall_known_extensions": False,
                "autoload_known_extensions": False,
            }
        )
        try:
            (row,) = con.execute(
                "SELECT base_commit,patch FROM read_parquet(?) WHERE instance_id=?",
                [str(path), key],
            ).fetchall()
        finally:
            con.close()
        require(row[0] == LOCK[key]["base"], "reference base")
        body, paths, omitted = selected(row[1], "django")
        st = read(folder / "state" / (key + ".json"))
        require(sorted(paths) == st["paths"], "additional reference files")
        out = folder / "references" / (key + ".diff")
        out.parent.mkdir(exist_ok=True)
        if not out.exists():
            with out.open("xb") as f:
                f.write(body.encode())
        require(out.read_bytes() == body.encode(), "different reference")
        output[key] = {"sha": sha(body.encode()), "omitted": omitted}
        print(key, paths, output[key])
    persist(folder / "references/pins.json", output)


def invoke(repo, request):
    begin = clock()
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run(
            [os.environ["MOSAIC_BENCH_PYTHON"], "-I", "-B", str(PROBE)],
            input=json.dumps(request).encode(),
            cwd=repo,
            capture_output=True,
            check=False,
            timeout=600,
            env={
                "HOME": tmp,
                "TMPDIR": tmp,
                "TZ": "UTC",
                "PATH": os.defpath,
                "LANG": "en_US.UTF-8",
            },
        )
        if p.returncode:
            return {"time": spent(begin), "error": p.stderr.decode(errors="replace")[-1500:]}
        return {"time": spent(begin), "points": json.loads(p.stdout)}


def grade(folder, dest, key, task, replay=False):
    st, _, common, programs, _ = controls(folder, key, task)
    ref = read(folder / "references/pins.json")[key]
    delta = (folder / "references" / (key + ".diff")).read_bytes()
    require(sha(delta) == ref["sha"], "reference changed")
    source(folder, task, False, LOCK[key]["archive"])
    base = programs[st["base"]]
    official = apply(base, delta.decode())
    oid = sha(official)
    trials, answers = jobs(folder, key, st, programs)
    chosen = {r["methods"]["cuts"]["answer"] for r in PICKS if r["case"] == key}
    edits = (
        trials | {k: v for k, v in answers.items() if k in chosen} | {oid: patch(base, official)}
    )
    request = {
        "id": key.split("-")[-1],
        "dependencies": common["dependencies"],
        "path": st["paths"][0],
    }
    results = {}
    charges = []
    (dest / key).mkdir(parents=True, exist_ok=True)
    for identity, body in edits.items():
        out = dest / key / (identity + ".json")
        pin = sha([sha(PROBE.read_bytes()), key, identity, request, sha(body)])
        if not out.exists():
            require(not replay, "missing comparison")
            t0 = clock()
            with tempfile.TemporaryDirectory(prefix="pcrr-compare-") as scratch:
                root = Path(scratch).resolve()
                unpack(folder / "base" / (key + ".tar.gz"), root, "django")
                if body:
                    apply_delta(root, body)

                def actual(root=root):
                    return sha({p: (root / p).read_bytes().decode() for p in st["paths"]})

                require(actual() == identity, "computed patch")
                checked = [invoke(root, request) for _ in range(2)]
                require(actual() == identity, "changed source")
            atomic(out, {"identity": pin, "tests": checked, "total": spent(t0)})
        rec = read(out)
        require(rec["identity"] == pin, "comparison changed")
        a, b = rec["tests"]
        if a.get("error") or b.get("error"):
            raise ValueError(a.get("error") or b["error"])
        require(a["points"] == b["points"] and a["points"], "inconsistent behavior")
        results[identity] = a["points"]
        charges.append(rec["total"])
        print(key, identity[:8], len(a["points"]), rec["total"], flush=True)
    reference = results[oid]
    groups = defaultdict(list)
    for name in reference:
        groups[json.loads(name)[0]].append(name)
    summary = {}
    for label, names in groups.items():
        good = {n for n in names if "returns" in reference[n]}
        values = {}
        for identity, data in results.items():
            require(data.keys() == reference.keys(), "call set")
            values[identity] = {
                "differences": sum(data[n] != reference[n] for n in good),
                "new_exceptions": sum("raises" in data[n] for n in good),
                "different_on_rejected_inputs": sum(
                    data[n] != reference[n] for n in set(names) - good
                ),
                "digest": sha({n: data[n] for n in names}),
            }
        summary[label] = {"calls": len(names), "comparable": len(good), "programs": values}
    return {
        "patch": ref,
        "reference": oid,
        "base": st["base"],
        "nominees": sorted(chosen),
        "groups": summary,
        "programs": len(results),
        "cost": cost(charges),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--directory", default="behavior")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--replay", action="store_true")
    args = p.parse_args()
    folder = args.root.resolve()
    if args.prepare:
        references(folder)
    else:
        tasks = roster(folder / "data")
        dest = folder / args.directory
        with concurrent.futures.ProcessPoolExecutor(args.jobs) as group:
            work = {k: group.submit(grade, folder, dest, k, tasks[k], args.replay) for k in KEYS}
            data = {k: v.result() for k, v in work.items()}
        persist(dest / "summary.json", data)
