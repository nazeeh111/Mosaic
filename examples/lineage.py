"""Recover a joint fix using only Git history and a previous failed job."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from quickstart import ROOT, call

CODE = """def order(sku, market, count):
    item = sku.lower()
    region = market.lower()
    quantity = -count
    return item, region, quantity, "draft"
"""
EDITS = (("sku.lower", "sku.upper"), ("market.lower", "market.upper"), ("-count", "count"))
PROBE = """import json
from orders import order
v = order("aZ", "ca", 3)
expected = ("AZ", "CA", 3, "order")
"""
GATE = """from orders import order
for sku in ("ab", "Xy", "é", "012"):
    for market in ("uk", "Ca", "Ελ", "ß"):
        for count in range(7):
            assert order(sku, market, count) == (sku.upper(), market.upper(), count, "order")
"""


def run(root, command):
    repo = root / "orders"
    repo.mkdir()
    store = root / "learned"
    path = repo / "orders.py"

    def git(*args):
        return call(
            [
                "git",
                "-c",
                "user.name=Demo",
                "-c",
                "user.email=demo@localhost",
                "-c",
                "commit.gpgSign=false",
                *args,
            ],
            repo,
        )

    def mosaic(*args, exit_code=0):
        return json.loads(call([*command, "--state", str(state), *map(str, args)], ROOT, exit_code))

    def commit(text, message):
        path.write_text(text, encoding="utf-8")
        git("add", "orders.py")
        git("commit", "-qm", message)

    git("init", "-q", "-b", "main")
    for i in (1, 2):
        state = root / f"task-{i}"
        # A maintainer changes the output format between releases.
        source = CODE if i == 1 else "# New release\n" + CODE.replace('"draft"', '"order"')
        commit(source, "release")
        if i == 1:
            tests = ["sku", "market", "count", "status"]
            probe = (
                PROBE
                + "print(json.dumps(dict(zip(['sku','market','count','status'], [x==y for x,y in zip(v, expected)]))))"
            )
        else:
            tests = ["complete"]
            probe = PROBE + "print(json.dumps({'complete':v==expected}))"
        spec = {
            "version": 1,
            "paths": ["orders.py"],
            "goal": "Normalize order records.",
            "probe": {"names": tests, "argv": ["{python}", "-c", probe]},
        }
        task = root / f"task-{i}.json"
        task.write_text(json.dumps(spec))
        mosaic("init", task, "--repo", repo)
        for j, (old, new) in enumerate(EDITS):
            branch = f"attempt-{i}-{j}"
            git("switch", "-qc", branch)
            commit(source.replace(old, new), "partial change")
            commit(source, "abandon attempt")
            git("switch", "-q", "main")
            result = mosaic("ingest", branch, "--branch", branch)
            assert result["accepted"] == 2 and result["distinct"] == 2
        if i == 1:
            first = mosaic("recover", "--memory", store, "--budget", 8, exit_code=1)
            assert first["status"] == "exhausted" and first["residual"]["missing"] == ["status"]
            assert first["memory"]["votes"] == 3
            assert mosaic("audit", Path(first["directory"]) / "report.json")["consistent"]
            receipt = mosaic("reproduce", Path(first["directory"]) / "next.json")
            assert receipt["contrast"]["check"] == "status"
            assert receipt["contrast"]["status"] == "not_observed"
            assert not receipt["checks"]["status"] and receipt["scope"] == "enumerated"
            print(
                "In release one all eight combinations failed. The only remaining check is status."
            )
            print("Three measured edit preferences saved.")
    # Give both searches the same evidence and one proposal. No cache reuse.
    cold = mosaic("recover", "--budget", 1, exit_code=1)
    assert cold["attempts"] == 1 and cold["status"] == "budget"
    warm = mosaic("recover", "--budget", 1, "--memory", store)
    folder = Path(warm["directory"])
    report = json.loads((folder / "report.json").read_bytes())
    assert (
        report["first_hit"] == 1 and report["cross_run_required"] and report["new_over_failed_pool"]
    )
    assert report["cost"]["recovery_model_calls"] == 0
    assert mosaic("audit", folder / "report.json")["decision_replay"]
    gate = root / "check.json"
    gate.write_text(
        json.dumps(
            {
                "version": 1,
                "paths": ["orders.py"],
                "goal": "Check complete orders.",
                "checks": {"orders": ["{python}", "-c", GATE]},
            }
        )
    )
    result = mosaic("certify", folder / "report.json", "--gate", gate)
    assert result["new_over_failed_pool"] and len(result["confirmations"]) == 2
    git("apply", "--check", str(folder / "solution.patch"))
    assert not git("status", "--porcelain")
    print("In release two all three branches reverted their improvements.")
    print(
        "One proposal without memory missed. With memory the combined patch passed 112 cases twice."
    )
    print((folder / "solution.patch").read_text())
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", action="store_true")
    parser.add_argument("--keep", type=Path)
    options = parser.parse_args()
    command = ["mosaic"] if options.installed else [sys.executable, "-B", "-m", "mosaic"]
    if options.keep:
        options.keep.mkdir(parents=True, exist_ok=False)
        print("Results", run(options.keep.resolve(), command))
    else:
        with tempfile.TemporaryDirectory(prefix="mosaic-git-") as tmp:
            run(Path(tmp).resolve(), command)
