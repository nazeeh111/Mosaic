"""Recheck a known single-proposal recovery after a later zero-budget miss."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from mosaic.audit import audit
from mosaic.ledger import Ledger

from .evidence import require, save, sha


def trial(source, state, budget, reuse, *, reduce=True):
    flags = ["--reuse"] if reuse else []
    if not reduce:
        flags.append("--no-reduce")
    start = time.monotonic()
    run = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "mosaic",
            "--state",
            str(state),
            "recover",
            "--coverage",
            "--budget",
            str(budget),
            *flags,
        ],
        cwd=source,
        check=False,
        stdout=subprocess.PIPE,
    )
    wall = time.monotonic() - start
    require(run.returncode in (0, 1), "unscored run")
    folder = Path(json.loads(run.stdout)["directory"])
    with Ledger(state) as log:
        data = log.report(folder.name)
        verdict = audit(log, folder / "report.json")
        require(log.latest() == folder.name and verdict["decision_replay"], "missing audit")
    require(bool(data["winner"]) == (run.returncode == 0), "unexpected CLI exit")
    require(
        len(data["confirmations"]) == 2 and all(not c["cached"] for c in data["confirmations"]),
        "recheck",
    )
    result = {
        "report": folder.name,
        "status": data["status"],
        "tree": data["tree"],
        "patch": data["patch_sha256"],
        "attempts": data["attempts"],
        "carried_from": data.get("carried_from"),
        "trace": [[r["role"], r["tree"], r["passed"], r["cached"]] for r in data["trace"]],
        "confirmations": [r["passed"] for r in data["confirmations"]],
        "cost": {
            k: data["cost"][k]
            for k in (
                "cache_hits",
                "profiles",
                "test_processes",
                "test_wall_seconds",
                "recovery_model_calls",
                "total_agent_usd",
            )
        },
        "wall": wall,
    }
    print(source.name, budget, reuse, result["status"], wall, flush=True)
    return result


def experiment(state, original, current, out):
    out.mkdir(parents=True, exist_ok=False)
    active = out / "initial"
    with Ledger(state) as source:
        parent = source.report(source.latest())
        require(
            audit(source, state / "results" / source.latest() / "report.json")["consistent"],
            "origin",
        )
        require(
            parent["status"] == "recovered" and parent["attempts"] == 1,
            "expected a single recovery",
        )
        with Ledger(active, source.ws.repo, source.ws.spec, source.ws.revision) as fresh:
            fresh.ingest(source.export(), "archive")
            result = {
                "base": source.ws.revision,
                "task": fresh.ws.key,
                "checks": len(fresh.ws.names),
            }
    result["versions"] = {
        name: sha(
            {file.name: sha(file.read_bytes()) for file in sorted((root / "mosaic").glob("*.py"))}
        )
        for name, root in (("original", original), ("current", current))
    }
    first = result["first"] = trial(current, active, 1, False)
    require(
        first["tree"] == parent["tree"] and first["patch"] == parent["patch_sha256"],
        "initial repair",
    )
    result["miss"] = trial(current, active, 0, False)
    require(result["miss"]["status"] == "budget", "expected budget miss")
    # Each arm starts from the same closed ledger. Copy only this experiment's
    # own state. A positive budget can re-discover cached proposals for free.
    for label, code, budget, reduce in [
        ("older", original, 0, True),
        ("retained", current, 0, True),
        ("replan", original, 1, True),
        ("first_hit", original, 1, False),
    ]:
        child = out / label
        shutil.copytree(active, child)
        result[label] = trial(code, child, budget, True, reduce=reduce)
    save(out / "result.json", result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("state", "original", "current", "out"):
        parser.add_argument("--" + field, type=Path, required=True)
    a = parser.parse_args()
    experiment(a.state.resolve(), a.original.resolve(), a.current.resolve(), a.out.resolve())


if __name__ == "__main__":
    main()
