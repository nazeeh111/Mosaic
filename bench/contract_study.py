"""Turn a previously exposed Django rejection into an executable contract."""

from __future__ import annotations

import argparse
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

from .evidence import read, require, sha
from .fresh_cli import DATA, HERE, trial
from .fresh_gate import checkout, upstream
from .fresh_pool import configure
from .native import apply_bytes, python
from .sources import prepare
from .study import atomic
from .verify_fresh import RESULTS, read_gz

CASE = "14155"
DISPLAY = HERE / "fixtures/display.py"


def child_cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def run(state, *args):
    command = [sys.executable, "-B", "-m", "mosaic", "--state", str(state), *map(str, args)]
    start, cpu = time.monotonic(), child_cpu()
    done = subprocess.run(command, capture_output=True, check=False, cwd=HERE.parent)
    if done.returncode not in (0, 1, 2) or not done.stdout.strip():
        raise ValueError(done.stderr[-800:])
    return {
        "seconds": time.monotonic() - start,
        "cpu": child_cpu() - cpu,
        "exit": done.returncode,
        "result": json.loads(done.stdout),
    }


def checks():
    return {
        "version": 1,
        "paths": ["django/urls/resolvers.py"],
        "support": ["django"],
        "goal": "Keep an informative representation of views and quote string fields.",
        "timeout": 1200,
        "checks": {
            n: [str(python(CASE)), "-IB", str(DISPLAY), n, str(DATA / "deps")]
            for n in ("bound", "quotes")
        },
    }


def controls(gate):
    start, cpu = time.monotonic(), child_cpu()
    records = {}
    grades = read_gz(RESULTS / "fresh-grades.json.gz")[CASE]
    with checkout(CASE) as directory:
        for name in ("negative", "positive"):
            if name == "positive":
                apply_bytes(directory, upstream(CASE))
            tree = sha({p: (directory / p).read_bytes().decode() for p in gate["paths"]})
            require(tree == grades[name]["tree"], "control drift")
            calls = {
                label: subprocess.run(
                    cmd,
                    cwd=directory,
                    env={"PATH": os.defpath, "HOME": str(directory)},
                    check=False,
                    timeout=1200,
                ).returncode
                for label, cmd in gate["checks"].items()
            }
            require(set(calls.values()) == {int(name == "negative")}, "calibration")
            records[name] = {"tree": tree, "exits": calls}
    return {
        "driver": sha(DISPLAY.read_bytes()),
        "controls": records,
        "seconds": time.monotonic() - start,
        "cpu": child_cpu() - cpu,
    }


def refine(parent, out):
    decision = read(parent / "decision.json")
    report = parent / "state/results" / decision["report"][:20] / "report.json"
    require(
        sha(read(report)) == decision["report"] and decision["status"] == "selected",
        "source report",
    )
    out.mkdir(parents=True, exist_ok=True)
    gate = checks()
    meta = out / "gate.json"
    calibration = out / "controls.json"
    if not meta.exists():
        atomic(meta, gate)
    require(read(meta) == gate, "changed commands")
    if not calibration.exists():
        atomic(calibration, controls(gate))
    require(read(calibration)["driver"] == sha(DISPLAY.read_bytes()), "driver changed")
    state = out / "state"
    certificate = out / "certify.json"
    if not certificate.exists():
        require(not state.exists(), "inspect interrupted certification")
        entry = run(parent / "state", "certify", report, "--gate", meta, "--refine-to", state)
        atomic(certificate, entry)
    receipt = read(certificate)["result"]
    require(receipt["report"] == decision["report"], "report changed")
    print("gate", receipt["status"], receipt.get("refinement"), flush=True)
    if "refinement" not in receipt:
        return
    for kind, flags in [("reuse", ["--reuse"]), ("fresh", [])]:
        measure = out / (kind + ".json")
        if not measure.exists():
            atomic(measure, run(state, "recover", "--budget", 0, *flags))
        result = read(measure)["result"]
        folder = Path(result["directory"])
        audit = out / (kind + "-audit.json")
        if not audit.exists():
            atomic(audit, run(state, "audit", folder / "report.json"))
        require(read(audit)["result"]["decision_replay"], "audit")
        print(kind, result["status"], result["cost"]["test_processes"], flush=True)
        task = folder / "next.json"
        replay = out / (kind + "-reproduce.json")
        if result["status"] == "inconclusive":
            print(kind, "no executable handoff", flush=True)
            continue
        if task.exists() and not replay.exists():
            atomic(replay, run(state, "reproduce", task))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("parent", "refine"))
    p.add_argument("--parent", type=Path, required=True)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    prepare(configure(), CASE)
    if args.action == "parent":
        trial(CASE, args.parent.resolve())
    elif args.out:
        refine(args.parent.resolve(), args.out.resolve())
    else:
        p.error("refine requires a new --out directory")


if __name__ == "__main__":
    main()
