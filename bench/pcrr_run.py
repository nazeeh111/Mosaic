"""Reproduce the baseline failure and the submitted partial success separately.

The reference implementation is never read. Candidate code must be reviewed
and run in a disposable environment with no secrets or network access.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import tempfile
from pathlib import Path

from .collective_runtime import clock, spent
from .evidence import ROOT, read, require, sha
from .pcrr_checkout import LOCK
from .pcrr_inputs import roster
from .sources import DATA
from .study import atomic


def inputs(folder, key, task):
    state = read(folder / "state" / (key + ".json"))
    root = folder / "trees" / key
    require(
        sha((folder / "tests" / (key + ".diff")).read_bytes()) == LOCK[key]["tests"], "test pin"
    )
    for p, h in state["test_files"].items():
        require(sha((root / p).read_bytes()) == h, "test bytes")
    programs = {}

    def load(root, oid):
        tree = {p: (root / p).read_bytes().decode() for p in state["paths"]}
        require(sha(tree) == oid, "program digest")
        programs[oid] = tree

    load(root, state["base"])
    for name, entry in state["states"].items():
        if entry["status"] == "applied":
            load(folder / "overlays" / name, entry["tree"])
    modules = []
    for p in state["tests"]:
        if not p.endswith(".py") or Path(p).name == "models.py":
            continue
        modules.append(p.removesuffix(".py").removeprefix("tests/").replace("/", "."))
    require(modules, "no modules")
    common = {
        "case": key,
        "modules": modules,
        "dependencies": str(DATA / "deps"),
        "names": list(dict.fromkeys(task["target"] + task["prior"])),
    }
    return state, root, common, programs


def invoke(root, common, tree, options=None):
    version = (
        "MOSAIC_LEGACY_PYTHON" if common["case"].startswith("sympy__") else "MOSAIC_BENCH_PYTHON"
    )
    cmd = [os.environ[version], "-I", "-B", str(ROOT / "pcrr_probe.py")]
    request = {**common, "tree": tree, **(options or {})}
    start = clock()
    with tempfile.TemporaryDirectory(prefix="pcrr-") as tmp:
        try:
            p = subprocess.run(
                cmd,
                input=json.dumps(request).encode(),
                cwd=root,
                timeout=600,
                capture_output=True,
                check=False,
                env={
                    "HOME": tmp,
                    "TMPDIR": tmp,
                    "PATH": os.defpath,
                    "TZ": "UTC",
                    "LANG": "en_US.UTF-8",
                },
            )
        except subprocess.TimeoutExpired:
            return {"time": spent(start), "error": "timeout"}
        if p.returncode:
            return {"time": spent(start), "error": p.stderr.decode(errors="replace")[-3000:]}
        result = json.loads(p.stdout)
        return {**result, "time": spent(start)}


def classify(t, base, trial):
    if base.get("error") or trial.get("error"):
        return {"status": "unavailable"}
    if base["labels"] != trial["labels"] or set(base["passed"]) != set(trial["passed"]):
        return {"status": "roster_changed"}
    target = set(t["target"])
    prior = set(t["prior"])
    require(
        not target & prior and set(base["labels"].values()) == target | prior, "different roster"
    )
    checks = base["labels"]
    before, after = base["passed"], trial["passed"]
    bug = [k for k in before if checks[k] in target and not before[k]]
    broken = [k for k in before if checks[k] in prior and before[k] and not after[k]]
    findings = {
        "base_fail": bug,
        "regressions": broken,
        "skips": len(base["skipped"]),
        "base_prior_fail": [k for k in before if checks[k] in prior and not before[k]],
        "unfixed": [k for k in after if checks[k] in target and not after[k]],
    }
    if not prior:
        status = "no_regression_tests"
    elif findings["base_prior_fail"]:
        status = "base_regression"
    elif not bug:
        status = "no_target_failure"
    elif any(checks[k] in target for k in base["skipped"]):
        status = "target_skip"
    elif findings["unfixed"]:
        status = "target_failed"
    elif not broken:
        status = "no_regression"
    else:
        status = "reproduced"
    return {"status": status, **findings}


def verify_control(folder, dest, key, task):
    st, root, common, programs = inputs(folder, key, task)
    results = {}
    path = dest / key
    path.mkdir(exist_ok=True)
    for oid, tree in programs.items():
        out = path / (oid + ".json")
        identity = sha(
            [
                st,
                common,
                oid,
                sha((ROOT / "pcrr_probe.py").read_bytes()),
                sha((ROOT / "pcrr_run.py").read_bytes()),
            ]
        )
        if not out.exists():
            result = invoke(root, common, tree)
            atomic(out, {"identity": identity, "result": result})
        data = read(out)
        require(data["identity"] == identity, "changed controls")
        r = results[oid] = data["result"]
        print(
            key,
            oid[:7],
            r["time"],
            len(r.get("failed", [])),
            r.get("error", "")[-140:].strip(),
            flush=True,
        )
    for name, row in st["states"].items():
        if row["status"] == "applied":
            c = classify(task, results[st["base"]], results[row["tree"]])
            print(name, c["status"], len(c.get("regressions", [])), flush=True)
    return key


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("keys", nargs="*")
    p.add_argument("--jobs", type=int, default=2)
    opts = p.parse_args()
    inputs_root = opts.root.resolve()
    tasks = roster(inputs_root / "data")
    opts.output.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ProcessPoolExecutor(opts.jobs) as group:
        order = opts.keys or sorted(LOCK, key=lambda k: (not k.endswith("13660"), k))
        work = [group.submit(verify_control, inputs_root, opts.output, k, tasks[k]) for k in order]
        for job in work:
            job.result()
