"""Experimental fallback removal for a local Mosaic handoff. Only --verify runs checks."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from mosaic.audit import validated
from mosaic.control import reproduce
from mosaic.execution import evaluate
from mosaic.ledger import Ledger
from mosaic.workspace import digest

from .fallback import proposals


def attempt(ledger, card, *, out=None, verify=None):
    ws = ledger.ws
    if card.name != "next.json" or (out is None) == (verify is None):
        raise ValueError("provide next.json and one output or verification path")
    info, report, _, task = validated(ledger, card.with_name("report.json"))
    if not task or report["status"] not in ("budget", "exhausted", "time_limit", "no_proposal"):
        raise ValueError("expected an unresolved search without checker errors")
    inputs = [{k: v for k, v in row.items() if k != "mask"} for row in report["snapshots"]]
    pin = report["fingerprint"]

    def current():
        if not ledger.current(info["id"], inputs) or ws.fingerprint() != pin:
            raise ValueError("changed inputs or environment, recover again")

    current()
    if ledger.disputed(report) or ledger.observed_success(pin):
        raise ValueError("later evidence superseded this task")
    failed = {
        row["tree"]
        for row in report["trace"]
        if row["role"] == "input"
        and row["passed"] is not None
        and row["passed"] != ws.target
        and not row.get("unknown")
    }
    versions = {
        row["tree"]: ledger.tree(row["tree"])
        for row in inputs
        if "fragment" not in row and row["tree"] in failed
    }
    for tree, proof in proposals(ws.base, versions):
        key = digest(tree)
        if not ws.admissible(tree) or ledger.previous(key, pin):
            continue
        patch = ws.patch(tree)
        if ws.apply(patch) != tree:
            raise ValueError("patch changed candidate bytes")
        result = {
            "report": info["id"],
            "tree": key,
            "patch_sha256": digest(patch),
            "derivation": proof,
            "recovery_model_calls": 0,
        }
        if out is not None:
            current()
            with os.fdopen(os.open(out, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "wb") as f:
                f.write(patch)
            return result | {"status": "unverified", "patch": str(out)}
        if verify.read_bytes() != patch:
            raise ValueError("reviewed patch differs from the proposed bytes")
        before = reproduce(ledger, card)
        receipts = []
        for _ in range(2):
            current()
            rec = evaluate(ws, tree, patch=patch, fingerprint=pin)
            receipts.append(ledger.measure(tree, pin, rec))
            current()
            if rec["error"] or ledger.contradiction(key, pin, rec["passed"]):
                raise ValueError("check failed to run or measurements disagreed")
            if rec["passed"] != ws.target:
                return result | {"status": "miss", "checks": rec["checks"], "evidence": receipts}
        return result | {
            "status": "public_pass",
            "witness": before["evidence"],
            "evidence": receipts,
        }
    return {"status": "no_proposal", "report": info["id"], "recovery_model_calls": 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card", type=Path)
    parser.add_argument("--state", type=Path, default=Path(".mosaic"))
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--out", type=Path, help="write the first proposal to a new private patch")
    actions.add_argument(
        "--verify", type=Path, help="verify reviewed bytes using this trusted ledger's checks"
    )
    args = parser.parse_args(argv)
    try:
        with Ledger(args.state) as ledger:
            result = attempt(ledger, args.card, out=args.out, verify=args.verify)
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(f"fallback: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0 if result["status"] in ("public_pass", "unverified") else 1


if __name__ == "__main__":
    sys.exit(main())
