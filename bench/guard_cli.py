"""Reconstruct the Requests trial as a new Git task and replay through the CLI."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .certificate_live import cli, contract
from .evidence import read
from .guard_trial import CASE
from .native import HERE, apply_bytes, python, upstream_diff
from .sources import DATA, candidates, manifest, prepare, unpack
from .study import atomic
from .verify_transfer import require

ORACLE = """import json,subprocess,sys
from pathlib import Path
oracle,grid,ref,deps=sys.argv[1:]
def test(*args):
    p=subprocess.run([sys.executable,'-IB',*args],check=True,capture_output=True)
    return json.loads(p.stdout)
data=test(oracle,'1142','.',deps,'requests/models.py')
assert data["executed"]==1 and not data["skipped"]
actual=test(grid,'.',deps)
expected=json.loads(Path(ref).read_bytes())
assert len(actual)==len(expected)==252
print(json.dumps({"upstream":data["passed"],"grid":actual==expected}))
"""

# Only replay the submitted diff and abandon it. No historical timing
# or command sequence is implied. Sampling is disabled by the interval.
REVERT = """import subprocess,sys
def git(*args):
    subprocess.run(["git","-c","user.name=Replay","-c","user.email=test@localhost",
                    "-c","commit.gpgSign=false",*args],check=True)
git("switch","-qc","attempt")
git("apply","--whitespace=nowarn",sys.argv[1])
git("commit","-qam","intermediate")
git("switch","-q","main")
raise SystemExit(9)
"""


def replay(study, dest):
    score = read(study / "score.json")
    ref = study / "reference.json"
    require(digest(read(ref)) == score["grid"]["reference"][0]["digest"], "different grid")
    lock = manifest()
    prepare(lock, CASE)
    pool = candidates(lock, [CASE])[CASE]
    recorded = read(study / "pool.json")
    donors = {k: v["tree"] for k, v in recorded.items() if "tree" in v}
    require(len(donors) == 6, "source roster changed")
    dest.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    state, repo = dest / "ledger", dest / "source"
    unpack(CASE, repo, include_tests=True)
    apply_bytes(repo, upstream_diff(CASE, True))
    git(repo, "init", "-q", "-b", "fixture")
    git(repo, "add", "--force", "--", "requests", "test_requests.py")
    git(repo, "-c", "user.name=Trial", "-c", "user.email=trial@localhost", "commit", "-qm", CASE)
    spec = {**contract(CASE, lock["tasks"][CASE]), "support": ["requests"]}
    exe = python(CASE)
    gate = {k: spec[k] for k in ("version", "goal", "paths", "timeout")}
    gate.update(
        support=["requests", "test_requests.py"],
        probe={
            "names": ["upstream", "grid"],
            "argv": [
                exe,
                "-IB",
                "-c",
                ORACLE,
                str(HERE / "oracle.py"),
                str(HERE / "request_grid.py"),
                str(ref),
                str(DATA / "deps"),
            ],
        },
    )
    atomic(dest / "task.json", spec)
    atomic(dest / "gate.json", gate)
    costs = {}

    def run(label, *args, expected=0):
        result, charge = cli(HERE.parent, state, *args, expected=expected)
        atomic(dest / (label + ".json"), {"result": result, "charge": charge})
        costs[label] = charge
        print(label, round(charge["seconds"], 2), flush=True)
        return result

    setup = time.monotonic() - start
    run("init", "init", dest / "task.json", "--repo", repo)
    chosen = next(x for x in score["methods"] if x["expanded"] and x["method"] == "adaptive")
    reenact = {name for names in chosen["donors"].values() for name in names}
    require(len(reenact) == 2, "expected two contributors")
    histories = {}
    for i, (name, oid) in enumerate(donors.items()):
        payload = pool[name]["patch"].encode()
        require(digest(payload) == recorded[name]["sha256"], "changed patch")
        path = dest / f"input-{i}.patch"
        path.write_bytes(payload)
        if name in reenact:
            row = run(
                f"import-{i}",
                "run",
                "--interval",
                "300",
                "--timeout",
                "240",
                "--agent",
                "git-replay",
                name,
                "--",
                sys.executable,
                "-B",
                "-c",
                REVERT,
                path,
                expected=1,
            )
            require(row["exit"] == 9 and row["terminal"] == score["base"], "did not revert")
            require(
                not row["events"] and not row["samples"] and row["git_history"]["captured"] == 1,
                "wrong capture path",
            )
            with Ledger(state) as ledger:
                first, last = [s for s in ledger.snapshots() if s["run"] == name]
                require(
                    first["label"].startswith("git-")
                    and first["tree"] == oid
                    and last["label"] == "terminal",
                    "missing commit",
                )
            histories[name] = row["git_history"]
        else:
            row = run(f"import-{i}", "snapshot", name, "--patch", path)
            require(row["tree"] == oid, "different submitted tree")
    outcome = run("recovery", "recover", "--budget", "12", "--seed", "378", "--propagate")
    folder = Path(outcome["directory"])
    report = folder / "report.json"
    audit = run("audit", "audit", report)
    require(audit["decision_replay"], "cannot reproduce decision")
    result = read(report)
    require(
        result["tree"] == chosen["solution"] and result["tree"] not in donors.values(),
        "changed solution",
    )
    require(
        result["new_over_failed_pool"] and result["cross_run_required"], "incorrect attribution"
    )
    with Ledger(state) as ledger:
        require(digest(ledger.ws.base) == score["base"], "changed base")
        require(
            ledger.ws.apply((folder / "solution.patch").read_bytes())
            == ledger.tree(result["tree"]),
            "patch differs",
        )
        for row in result["trace"]:
            full = score["probes"][row["tree"]]["bits"]
            require(row["passed"] == full & ~row["unknown"], "public replay disagreement")
    receipt = run("certification", "certify", report, "--gate", dest / "gate.json")
    require(receipt["new_over_failed_pool"] and len(receipt["confirmations"]) == 2, "gate failed")
    require(not git(repo, "status", "--porcelain"), "modified checkout")
    proof = {
        "task": result["task"],
        "report": digest(result),
        "tree": result["tree"],
        "patch": result["patch_sha256"],
        "attempts": result["attempts"],
        "first": result["first_hit"],
        "donors": result["donors"],
        "propagated": result["propagated"],
        "audit": audit,
        "cost": result["cost"],
        "reenacted": histories,
        "commands": costs,
        "setup": setup,
        "wall": time.monotonic() - start,
        "gate": receipt,
    }
    atomic(dest / "summary.json", proof)
    print("checked", proof["tree"], proof["wall"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, default=DATA / "guard-trial")
    parser.add_argument("--out", type=Path, default=DATA / "guard-cli")
    args = parser.parse_args()
    replay(args.study.resolve(), args.out.resolve())
