"""Fresh physical checkouts, sealed Git patches and a standalone test runner."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import tempfile
from pathlib import Path

from mosaic.workspace import git

from .collective_runtime import clock, spent
from .evidence import ROOT, read, require, sha
from .pcrr_checkout import LOCK, unpack
from .pcrr_controls import controls, roster
from .pcrr_sources import source
from .study import atomic, patch

JUDGE = ROOT / "pcrr_disk.py"
FROZEN = read(ROOT / "results/pcrr/decisions.json")
SEAL = "630c37c5c2726e3f166da72fb24bbd49de9c2bd09347c5d0fc434da234f2ada0"
require(sha(FROZEN) == SEAL, "public decisions changed")


def run_disk(root, request):
    version = (
        "MOSAIC_LEGACY_PYTHON" if request["case"].startswith("sympy__") else "MOSAIC_BENCH_PYTHON"
    )
    begin = clock()
    with tempfile.TemporaryDirectory(prefix="judge-") as home:
        try:
            run = subprocess.run(
                [os.environ[version], "-I", "-B", str(JUDGE)],
                input=json.dumps(request).encode(),
                cwd=root,
                timeout=600,
                env={
                    "PATH": os.defpath,
                    "TZ": "UTC",
                    "LANG": "en_US.UTF-8",
                    "HOME": home,
                    "TMPDIR": home,
                },
                capture_output=True,
                check=False,
            )
        except subprocess.TimeoutExpired:
            result = {"error": "timeout"}
        else:
            if run.returncode:
                result = {"error": run.stderr.decode(errors="replace")[-3000:]}
            else:
                result = json.loads(run.stdout)
    return {**result, "time": spent(begin)}


def apply_delta(root, delta):
    for check in (["--check"], []):
        git(root, "apply", "--no-index", "--whitespace=nowarn", *check, "-", data=delta)


def physical(folder, st, request, oid, delta, extra=None):
    begin = clock()
    key = st["id"]
    with tempfile.TemporaryDirectory(prefix="pcrr-grade-") as scratch:
        root = Path(scratch).resolve()
        unpack(folder / "base" / (key + ".tar.gz"), root, LOCK[key]["repo"].split("/")[0])
        tests = (folder / "tests" / (key + ".diff")).read_bytes()
        require(sha(tests) == LOCK[key]["tests"], "different test contract")
        apply_delta(root, tests)
        require(
            all(sha((root / p).read_bytes()) == h for p, h in st["test_files"].items()),
            "different test bytes",
        )
        if extra is not None:
            apply_delta(root, extra)
        files = list(st["test_files"])

        def capture():
            return {p: sha((root / p).read_bytes()) for p in files}

        def tree():
            return {p: (root / p).read_bytes().decode() for p in st["paths"]}

        pinned = capture()
        base = tree()
        require(sha(base) == st["base"], "different base")
        if delta:
            apply_delta(root, delta)
        require(sha(tree()) == oid and pinned == capture(), "different nominated tree")
        require(patch(base, tree()) == delta, "different patch")
        outcome = run_disk(root, request)
        require(sha(tree()) == oid and pinned == capture(), "mutated source or tests")
    return {**outcome, "total": spent(begin)}


def record(folder, dest, st, request, oid, delta, role, extra=None, replay=False):
    key = st["id"]
    ident = sha(
        [
            SEAL,
            st,
            request,
            oid,
            sha(delta),
            role,
            sha(JUDGE.read_bytes()),
            sha(Path(__file__).read_bytes()),
            sha(extra) if extra else None,
        ]
    )
    out = dest / key / (oid + "-" + role + ".json")
    if not out.exists():
        require(not replay, "missing grade")
        data = physical(folder, st, request, oid, delta, extra)
        atomic(out, {"identity": ident, "result": data})
    saved = read(out)
    require(saved["identity"] == ident, "grade identity")
    result = saved["result"]
    if "error" not in result:
        require(
            set(result["passed"]) == set(request["tests"])
            and all(type(v) is bool for v in result["passed"].values())
            and sorted(k for k, v in result["passed"].items() if not v) == result["failures"],
            "inconsistent verdict",
        )
    if not replay:
        print(
            key,
            oid[:8],
            role,
            result["total"],
            len(result.get("failures", [])),
            result.get("error", "")[-150:].strip(),
            flush=True,
        )
    return result


def jobs(folder, key, st, programs):
    assigned = [a for a in FROZEN["assignments"] if a["case"] == key]
    a = st["base"]
    require(assigned and {q["base"] for q in assigned} == {a}, "changed base")
    trials = {
        oid: patch(programs[a], programs[oid]) for oid in [a, *[r["donor"] for r in assigned]]
    }
    winners = {}
    for assignment in assigned:
        donor = assignment["donor"]
        for method in assignment["methods"].values():
            if oid := method["answer"]:
                delta = (folder / "search" / key / donor / (oid + ".patch")).read_bytes()
                require(
                    sha(delta) == method["patch"] and winners.setdefault(oid, delta) == delta,
                    "nomination",
                )
    require(not trials.keys() & winners.keys(), "nominee already in pool")
    return trials, winners


def work(folder, dest, key, task, replay=False):
    st, _, common, programs, rows = controls(folder, key, task)
    source(folder, task, False, LOCK[key]["archive"])
    trials, winners = jobs(folder, key, st, programs)
    names = common.pop("names") if key.startswith("sympy__") else sorted(rows[st["base"]]["passed"])
    require(set(names) == rows[st["base"]]["passed"].keys(), "wrong test ids")
    req = {k: common[k] for k in ("case", "modules", "dependencies")}
    req.update(paths=st["paths"], tests=names)
    (dest / key).mkdir(parents=True, exist_ok=True)
    records = {}
    for oid, delta in trials.items():
        row = record(folder, dest, st, req, oid, delta, "control", replay=replay)
        records[oid] = [row]
        if row.get("passed") != rows[oid]["passed"]:
            print(key, oid[:8], "control mismatch", flush=True)
    for oid, delta in winners.items():
        first = record(folder, dest, st, req, oid, delta, "grade", replay=replay)
        records[oid] = [first]
        if not first.get("error") and not first["failures"]:
            records[oid].append(record(folder, dest, st, req, oid, delta, "confirm", replay=replay))
    return rows, records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("keys", nargs="*")
    p.add_argument("--jobs", type=int, default=2)
    args = p.parse_args()
    root = args.root.resolve()
    keys = sorted({a["case"] for a in FROZEN["assignments"]})
    tasks = roster(root / "data")
    batch = args.keys or keys
    require(set(batch) <= set(keys) and len(batch) == len(set(batch)), "case roster")
    with concurrent.futures.ProcessPoolExecutor(args.jobs) as group:
        requests = [group.submit(work, root, args.output.resolve(), k, tasks[k]) for k in batch]
        for r in requests:
            r.result()
