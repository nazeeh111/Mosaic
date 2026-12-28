"""Run a one-proposal Mosaic CLI trial on real Django submissions and independently grade it."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from mosaic.ledger import Ledger
from mosaic.workspace import git

from .evidence import read, require, sha
from .fresh_gate import checkout, methods, outcome
from .fresh_pool import DATA, HERE, TASKS, configure, load
from .native import python
from .sources import prepare, unpack
from .study import atomic
from .verify_fresh import PLANS, RESULTS, read_gz

CASES = ("14608", "15741", "15916")


def cli(state, *argv):
    start = time.monotonic()
    child = subprocess.run(
        [sys.executable, "-B", "-m", "mosaic", "--state", str(state), *argv],
        capture_output=True,
        check=False,
        cwd=HERE.parent,
    )
    if child.returncode not in (0, 1):
        raise ValueError(child.stderr[-600:], child.stdout[-400:])
    return json.loads(child.stdout), time.monotonic() - start


def trial(case, folder):
    start = time.monotonic()
    prepare(configure(), case)
    pool, base, inputs = load(case)
    public = read_gz(RESULTS / "fresh-search.json.gz")[case]
    require(public["identity"]["pool"] == pool, "changed eligibility")
    data = public["public"]
    names = data["names"]
    require(data["base"] == sha(base) and data["inputs"] == list(inputs), "input mismatch")
    # The support tree contains just the package, with the same bytes as
    # the pinned upstream commit and no upstream test patch.
    directory = folder / "source"
    state = folder / "state"
    folder.mkdir(parents=True, exist_ok=False)
    unpack(case, directory, include_tests=False)
    git(directory, "init", "-q", "-b", "local")
    git(directory, "add", "-f", "--", "django")
    git(
        directory,
        "-c",
        "user.name=Trial",
        "-c",
        "user.email=test@localhost",
        "commit",
        "-qm",
        TASKS[case]["base"],
    )
    spec = {
        "version": 1,
        "paths": list(base),
        "support": ["django"],
        "goal": "Satisfy the frozen public behaviors.",
        "probe": {
            "argv": [
                str(python(case)),
                "-IB",
                str(HERE / "fresh_probe.py"),
                case,
                str(DATA / "deps"),
                str(HERE / "fresh_checks.py"),
            ],
            "names": names,
        },
        "timeout": 1200,
    }
    with Ledger(state, directory, spec) as log:
        require(log.ws.base == base, "different Git checkout")
        for name, item in sorted(pool.items()):
            if key := item.get("tree"):
                log.record(name, "terminal", inputs[key])
    setup = time.monotonic() - start
    print(case, "prepared", setup, flush=True)
    response, elapsed = cli(state, "recover", "--budget", "1", "--propagate", "--no-reduce")
    report = Path(response["directory"]) / "report.json"
    audited, audit_s = cli(state, "audit", str(report))
    require(audited["consistent"] and audited["decision_replay"], "failed audit")
    r = read(report)
    trace = r["trace"]
    require(
        [row["tree"] for row in trace if row["role"] in ("base", "input")] == [sha(base), *inputs],
        "changed controls",
    )
    for row in trace:
        if row["role"] in ("base", "input"):
            require(row["passed"] == data["measurements"][row["tree"]]["bits"], "outcome drift")
    result = {
        "case": case,
        "base": TASKS[case]["base"],
        "identity": sha(public),
        "source": r["base"],
        "setup": setup,
        "seconds": elapsed,
        "audit": audit_s,
        "report": sha(r),
        "cost": r["cost"],
        "decisions": [[row["tree"], row["role"], row["passed"], row["decision"]] for row in trace],
        "status": r["status"],
        "tree": r.get("tree"),
        "patch": r.get("patch_sha256"),
        "donors": r.get("donors"),
        "cross_run_required": r.get("cross_run_required"),
        "new": r.get("new_over_failed_pool"),
        "confirmations": [t["passed"] for t in r["confirmations"]],
    }
    if r["winner"] is not None:
        with Ledger(state) as log:
            require(
                sha(log.ws.apply((report.parent / "solution.patch").read_bytes())) == r["tree"],
                "patch drift",
            )
    atomic(folder / "decision.json", result)
    print(
        case,
        result["status"],
        trace[-1]["decision"],
        r["cost"]["test_processes"],
        round(elapsed, 2),
        flush=True,
    )


def check(case, folder):
    trial = read(folder / "decision.json")
    if not trial["new"]:
        return
    with Ledger(folder / "state") as log:
        raw = log.report(trial["report"][:20])
        require(sha(raw) == trial["report"], "different search")
        output = log.tree(trial["tree"])
        base = log.ws.base
    for n in (1, 2):
        path = folder / f"check-{n}.json"
        if not path.exists():
            start = time.monotonic()
            with checkout(case) as root:
                require(methods(case, root) == PLANS[case], "different checks")
                setup = time.monotonic() - start
                r = outcome(root, case, PLANS[case], base, output)
                r["elapsed"] = time.monotonic() - start - setup
                r["checkout"] = setup
                atomic(path, r)
        r = read(path)
        require(r["tree"] == trial["tree"] and r["patch"] == trial["patch"], "different edit")
        print(case, n, len(r.get("passed", {})), r.get("failed"), r.get("error"), flush=True)
        if r.get("error") or r["failed"]:
            break


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("recover", "grade"))
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    out = args.out.resolve()
    if args.stage == "grade":
        require(all((out / c / "decision.json").exists() for c in CASES), "unsealed")
    for case in CASES:
        folder = out / case
        if args.stage == "grade":
            check(case, folder)
        elif not (folder / "decision.json").exists():
            trial(case, folder)
        else:
            record = read(folder / "decision.json")
            with Ledger(folder / "state") as log:
                require(sha(log.report(log.latest())) == record["report"], "superseded")
            print(case, "retained", record["report"][:20], flush=True)


if __name__ == "__main__":
    main()
