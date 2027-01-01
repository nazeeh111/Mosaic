"""Rebuild a combined patch or a contribution task without running user code."""

from __future__ import annotations

import math
from pathlib import Path

from .audit import _read, _require, _same, validated
from .combine import command, eligible, frame, scope, steps
from .labels import checked_calls, examples
from .workspace import digest


def audit(ledger, receipt):
    receipt = Path(receipt)
    folder = receipt.parent
    data = _read(receipt)
    ws = ledger.ws
    _require(
        receipt.name == "report.json" and folder.name == digest(data)[:20], "combination identity"
    )
    _require(data["version"] == 1 and ledger.report(data["report"])["winner"] is None, "parent")
    parent = ledger.state / "results" / data["report"] / "report.json"
    _, prior, space, task = validated(ledger, parent)
    _require(
        task and prior["status"] in ("budget", "exhausted", "no_proposal", "time_limit"),
        "unsuccessful report",
    )
    path, name, signature, body = frame(ws, data["call"])
    cases = examples(folder / "examples.json")
    if data["from_tests"]:
        _require(_same(checked_calls(ws, path, name), cases), "literal examples")
    programs = data["programs"]
    _require(
        data["scope"] == scope(data["report"], data["call"], cases, programs, data.get("simplify")),
        "call scope",
    )
    ids = [p["tree"] for p in programs]
    previous = list(eligible(ws, prior, space))
    excluded = set(data["excluded"])
    _require(
        [k for k in previous if k not in excluded] == ids and excluded <= set(previous),
        "contributors",
    )
    bodies = [body(ledger.tree(k)) for k in ids]
    extra = None
    if "contribution" in data:
        info = data["contribution"]
        source = (folder / "contribution.py").read_bytes().decode()
        tree = {**ws.base, path: source}
        _require(digest(tree) == info["tree"], "additional source")
        extra = {k: info[k] for k in ("tree", "signs", "outcomes")}
        extra["source"] = source
        bodies.append(body(tree))
    trials = data.get("trials", [])
    fp = prior["fingerprint"]
    seen = []
    last = 0

    def check(tree, patch):
        nonlocal last
        _require(len(seen) < len(trials), "missing attempt")
        wanted = trials[len(seen)]
        seen.append(wanted)
        proof = {k: wanted[k] for k in ("examples_passed", "answers", "runs")}
        passed = proof["answers"] == digest([c["expected"] for c in cases])
        _require(
            proof["examples_passed"] is passed and len(proof["runs"]) == 2 * int(passed),
            "confirmation count",
        )
        scores = []
        for event in proof["runs"]:
            _require(
                type(event["evidence"]) is int and event["evidence"] > last, "confirmation order"
            )
            last = event["evidence"]
            record = ledger.evidence(digest(tree), fp, event)
            _require(
                not record["error"]
                and not record.get("unknown")
                and set(record["checks"]) == set(ws.names),
                "incomplete trial",
            )
            score = sum((1 << i) for i, n in enumerate(ws.names) if record["checks"][n] is True)
            _require(record["passed"] == score, "confirmation bits")
            scores.append(score)
        _require(len(set(scores)) <= 1, "unstable confirmations")
        return scores == [ws.target, ws.target] and ws.admissible(tree), proof

    result, solution = steps(
        ws, signature, path, programs, bodies, cases, extra, check, data.get("simplify")
    )
    if extra:
        result["contribution"].pop("source")
    fields = {
        "version",
        "report",
        "call",
        "scope",
        "programs",
        "excluded",
        "from_tests",
        "cost",
        "simplify",
    }
    _require(
        _same(result, {k: v for k, v in data.items() if k not in fields}), "combination replay"
    )
    if solution is not None:
        _require((folder / "solution.patch").read_bytes() == solution, "solution bytes")
    else:
        _require(not (folder / "solution.patch").exists(), "unverified patch")
    if result["status"] == "missing":
        expected = {
            k: data[k] for k in ("call", "witness_cells", "requirements", "scope", "widths", "kind")
        }
        expected.update(examples=cases, check=command(ledger.state, folder, data))
        _require(_same(expected, _read(folder / "next.json")), "contribution task")
    cost = data["cost"]
    _require(
        cost["recovery_model_calls"] == 0
        and cost["total_processes"] == cost["processes"] + cost["test_processes"]
        and cost["calls"] == len(cases) * cost["processes"]
        and math.isfinite(cost["seconds"])
        and cost["seconds"] >= 0,
        "process accounting",
    )
    return {
        "consistent": True,
        "decision_replay": True,
        "status": result["status"],
        "report": data["report"],
        "checks": len(ws.names),
        "programs": len(programs),
        "trials": len(seen),
    }
