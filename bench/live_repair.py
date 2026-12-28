"""Capture, recover, audit and certify a real failed agent run on the original Git commit."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from mosaic.ledger import Ledger
from mosaic.workspace import canonical, digest, git, resolve

from .evidence import read
from .exposure import earlier
from .native import python
from .partition_study import HERE, ROOT, TASKS, fetch
from .regression_states import inspect
from .sources import DATA
from .study import atomic

CASE = "16560"
TASK = TASKS[CASE]
REV = TASK["base"]


def pin(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"changed trial input {path.name}")
    else:
        path.write_bytes(data)


def prepare(folder, repo):
    folder.mkdir(parents=True, exist_ok=True)
    if not repo.exists():
        repo.mkdir()
        git(repo, "init", "-q", "-b", "local")
        git(repo, "fetch", "--depth=1", "--no-tags", "https://github.com/django/django.git", REV)
    if resolve(repo, REV) != REV:
        raise ValueError("different Django source")
    archive = read(HERE / "regression-states.json")["archives"]["verified"]
    ROOT.mkdir(parents=True, exist_ok=True)
    inspect(ROOT, archive, TASK["id"], {})
    submitted, _, report = fetch(CASE)
    pin(folder / "agent.patch", submitted)
    controls = earlier(CASE)
    delta = []
    for entry in read(DATA / "upstream/16560.files"):
        name = entry["filename"]
        if name.startswith("tests/") and name.endswith(".py"):
            delta.append(f"--- a/{name}\n+++ b/{name}\n" + entry["patch"] + "\n")
    tests = folder / "tests.patch"
    pin(tests, "".join(delta).encode())
    names = sorted(report["FAIL_TO_PASS"]["success"] + report["PASS_TO_PASS"]["failure"])
    specs = {}
    for stage in ("public", "gate"):
        extra = []
        if stage == "public":
            cfg = {"ids": controls["public"], "labels": names}
            checks = cfg["ids"]
        else:
            expected = read(HERE / "results/partition-challenge.json")[CASE]
            script = HERE / "partition_edges.py"
            if digest(script.read_bytes()) != expected["fixture"]:
                raise ValueError("comparison program changed")
            extra = [script]
            cfg = {
                "ids": controls["full"],
                "labels": names + sorted(report["PASS_TO_PASS"]["success"]),
                "digest": expected["reference"],
                "count": expected["count"],
            }
            checks = [*cfg["ids"], "additional"]
        path = folder / (stage + "-tests.json")
        pin(path, canonical(cfg).encode())
        cmd = [
            python(CASE),
            "-IB",
            HERE / "live_contract.py",
            stage,
            path,
            tests,
            HERE / "partition_driver.py",
            DATA / "deps",
            *extra,
        ]
        spec = {
            "version": 1,
            "goal": "Honor custom validation codes while preserving existing uniqueness errors.",
            "paths": TASK["paths"],
            "support": ["django", "tests/constraints", "tests/postgres_tests/test_constraints.py"],
            "probe": {"argv": list(map(str, cmd)), "names": checks},
            "timeout": 1500,
            "epoch": digest((HERE / "deps.json").read_bytes()),
        }
        specs[stage] = spec
        pin(folder / (stage + ".json"), canonical(spec).encode())
    return specs


def run(folder, repo, specs, *, task, trace, known, arm, older=()):
    revision = task["base"]
    trace_id = task.get("trajectory") or task["trace"]
    state = folder / "state"
    elapsed = {}

    def cli(stage, *argv):
        cmd = [sys.executable, "-B", "-m", "mosaic", "--state", state, stage, *argv]
        start = time.monotonic()
        proc = subprocess.run(cmd, capture_output=True, timeout=14400, check=False, cwd=HERE.parent)
        if proc.returncode:
            raise ValueError((stage, proc.stderr[-500:], proc.stdout[-700:]))
        seconds = round(time.monotonic() - start, 2)
        elapsed.setdefault(stage, []).append(seconds)
        print(stage, seconds, "seconds", flush=True)
        return json.loads(proc.stdout)

    if not (state / "mosaic.sqlite3").exists():
        cli("init", folder / "public.json", "--repo", repo, "--base", revision)
    with Ledger(state) as log:
        if log.ws.spec != specs["public"] or log.ws.revision != revision or log.ws.repo != repo:
            raise ValueError("existing task differs")
        prior = log.runs()
        files = len(log.ws.files)
        original = digest(log.ws.base)
    if not prior:
        cli("ingest", "gemini", trace)
    if older:
        with Ledger(state) as log:
            previous = {s["run"]: s["tree"] for s in log.snapshots()}
        for name, filename, tree_id in older:
            key = previous.get(name)
            if key is None:
                key = cli("snapshot", name, "--patch", filename)["tree"]
            if key != tree_id:
                raise ValueError("input identity changed")
    with Ledger(state) as log:
        (event,) = log.runs()
        attempt = event["outcome"]
        entered = log.snapshots()
        if (
            event["run"] != "gemini"
            or attempt["input_digest"] != trace_id
            or original != known["base"]
            or {s["tree"] for s in entered if s["run"] == "gemini"} != {known["submitted"]}
            or {s["run"] for s in entered} != {"gemini", *(r[0] for r in older)}
            or list(dict.fromkeys(s["tree"] for s in entered))
            != known.get("inputs", [known["submitted"]])
        ):
            raise ValueError("unexpected input pool")
        latest = log.latest()
    if latest:
        out = state / "results" / latest
    else:
        out = Path(cli("recover", "--budget", "1", "--coverage")["directory"])
    report = out / "report.json"
    audit = cli("audit", report)
    decision = read(report)
    if decision["fingerprint"] != log.ws.fingerprint():
        raise ValueError("test environment changed, use a fresh --root for both fetch and run")
    if not (
        audit["consistent"]
        and audit["decision_replay"]
        and decision["new_over_failed_pool"]
        and decision["attempts"] == 1
        and decision["trace"][-1]["decision"]["arm"] == arm
    ):
        raise ValueError("failed to replicate transfer")
    gate = folder / "certification.json"
    if not gate.is_file():
        atomic(gate, cli("certify", report, "--gate", folder / "gate.json"))
    receipt = read(gate)
    if not (
        receipt["new_over_failed_pool"]
        and receipt["report"] == digest(decision)
        and len(receipt["confirmations"]) == 2
        and all(all(r["checks"].values()) for r in receipt["confirmations"])
    ):
        raise ValueError("unconfirmed answer")
    timing = decision["cost"]

    def score(row):
        return {
            "tree": row["tree"],
            "passed": sum(row["checks"].values()),
            "count": len(row["checks"]),
            "seconds": row.get("seconds", row.get("duration")),
        }

    summary = {
        "base_commit": revision,
        "case": task["id"],
        "files": files,
        "trace": trace_id,
        "attempt": {
            "calls": attempt["api_calls"],
            "observed_span": attempt["observed_span"],
            "usd": timing["total_agent_usd"],
            "events": len(entered),
            "distinct": len({s["tree"] for s in entered}),
        },
        "patch": decision["patch_sha256"],
        "answer": decision["tree"],
        "tests": list(map(score, decision["trace"] + decision["confirmations"])),
        "gate": list(map(score, [receipt["base"], *receipt["inputs"], *receipt["confirmations"]])),
        "cost": {
            k: timing[k]
            for k in (
                "test_wall_seconds",
                "test_processes",
                "recovery_model_calls",
                "profiles",
                "profile_errors",
            )
        },
        "recovery_s": decision["wall_seconds"],
        "novel": receipt["new_over_failed_pool"],
        "audited": audit["decision_replay"],
        "decision": decision["trace"][-1]["decision"],
    }
    if older:
        summary["archive_count"] = len(older) + 1
        summary["support"] = decision["branches"][str(summary["decision"]["edit"])]
        summary["donors"] = decision["donors"]
        summary["cross_run_required"] = decision["cross_run_required"]
    if {"init", "recover", "audit", "certify"} <= elapsed.keys():
        summary["cli_seconds"] = elapsed
    elif (folder / "summary.json").exists():
        prior = read(folder / "summary.json")
        if "cli_seconds" in prior and {**summary, "cli_seconds": prior["cli_seconds"]} == prior:
            summary = prior
    atomic(folder / "summary.json", summary)
    print(out / "solution.patch", flush=True)
    print(folder / "summary.json", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["fetch", "run"])
    p.add_argument("--root", type=Path, default=DATA / "live-repair")
    p.add_argument("--repo", type=Path, help="existing Git checkout containing the pinned commit")
    args = p.parse_args()
    folder = args.root.resolve()
    repo = args.repo.resolve() if args.repo else folder / "django"
    if args.stage == "run" and not (folder / "agent.patch").is_file():
        p.error("fetch and inspect the published inputs first")
    specs = prepare(folder, repo)
    if args.stage == "fetch":
        print("Review the terminal patch, upstream tests and pinned trace before execution.")
        print(folder / "agent.patch", ROOT / "16560.trajectory", folder / "tests.patch", sep="\n")
    else:
        run(
            folder,
            repo,
            specs,
            task=TASK,
            trace=ROOT / "16560.trajectory",
            known=earlier(CASE),
            arm="transfer",
        )


if __name__ == "__main__":
    main()
