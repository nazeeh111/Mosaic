"""Carry an independently discovered divergence into an executable new contract."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from mosaic.audit import audit
from mosaic.engine import recover, verify
from mosaic.ledger import Ledger
from mosaic.workspace import digest

from .native import apply_bytes, checkout, python, run, upstream_diff
from .sources import DATA, LOCK, prepare, unpack


def retry(parent):
    case = "11206"
    review = json.loads((parent / "review.json").read_bytes())
    prepare(json.loads(LOCK.read_bytes()), case)
    with Ledger(parent / "revision") as old:
        path = old.state / "results" / review["revised"][:20]
        report = json.loads((path / "report.json").read_bytes())
        payload = (path / "solution.patch").read_bytes()
        if digest(report) != review["revised"] or digest(payload) != review["patch"]:
            raise ValueError("unexpected previous result")
        prior = old.ws.apply(payload)
        if digest(prior) != report["tree"]:
            raise ValueError("failed to reconstruct previous patch")
        data = old.export()
        spec = old.ws.spec
    dest = Path(tempfile.mkdtemp(dir=DATA, prefix="signed-"))
    print("New contract", dest, flush=True)
    root = dest / "pinned"
    unpack(case, root, include_tests=False)
    probe = Path(__file__).with_name("decimal_check.py").resolve()
    command = [python(case), "-I", "-B", str(probe), "signed", str(root), str(DATA / "deps")]
    spec["goal"] = (
        "Format tiny decimals. At zero places keep -0 for -0.1 while -0.04 renders as 0. "
        "Retain ordinary negative values, tiny numbers, custom separators and scientific notation."
    )
    spec["probe"]["names"].append("signed-zero")
    spec["probe"]["argv"] = command
    with Ledger(dest / "ledger", parent / "source", spec) as state:
        state.ingest(data, "retest", retest=True)
        state.record("first-repair", "discrepancy", prior)
        with checkout(case, tests=False) as gold:
            apply_bytes(gold, upstream_diff(case, False))
            reference = {p: (gold / p).read_bytes().decode() for p in state.ws.base}
            ok = verify(state, reference)
            if not ok["passed"]:
                raise ValueError("positive control failed")
            result, path = recover(state, budget=24)
            audit(state, path / "report.json")
            regression = next(r for r in result["trace"] if r["tree"] == report["tree"])
            if regression["passed"] != 63:
                raise ValueError("unexpected regression behavior")
            print("Outcome", result["status"], result["attempts"], path, flush=True)
            if result.get("residual"):
                card = json.loads((path / "next.json").read_bytes())
                tree = state.ws.apply((path / "witness.patch").read_bytes())
                rerun = verify(state, tree)
                if rerun["passed"] or rerun["runs"][0]["passed"] != 63:
                    raise ValueError("unexpected witness")
                print("Residual", card["missing"], card["scope"], flush=True)
                return
            if result["winner"] is None:
                raise ValueError("no verified result")
            patch = (path / "solution.patch").read_bytes()
            with checkout(case, tests=True) as actual:
                apply_bytes(actual, patch)
                record = run(case, actual, "oracle")
                diff_cmd = [*command[:4], "audit", *command[5:], str(actual), str(gold)]
                other = json.loads(
                    subprocess.run(diff_cmd, timeout=240, check=True, capture_output=True).stdout
                )
                (dest / "check.json").write_text(
                    json.dumps({"oracle": record, "differential": other}, indent=2) + "\n"
                )
                print("Upstream", record.get("passed"), other, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("prior", type=Path)
    retry(parser.parse_args().prior.resolve())
