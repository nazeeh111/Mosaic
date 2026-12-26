"""Bounded model-facing loop, separate from model-free recovery."""

from __future__ import annotations

import json
import math
from pathlib import Path

from .engine import recover, verify
from .execution import capture, evaluate
from .workspace import Workspace, _check_command, digest


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resume_point(ledger, card):
    """Require a fresh reproduction before an external command is started."""
    task = read_json(card)
    ws = ledger.ws
    patch = Path(card).with_name("witness.patch").read_bytes()
    if task["task"] != ws.key or task["patch_sha256"] != digest(patch):
        raise ValueError("handoff identity mismatch")
    tree = ws.apply(patch)
    if digest(tree) != task["tree"]:
        raise ValueError("handoff tree mismatch")
    record = verify(ledger, tree)["runs"][0]
    current = record["checks"]
    if (
        record["error"]
        or sorted(task["missing"]) != sorted(k for k, v in current.items() if not v)
        or sorted(task["preserve"]) != sorted(k for k, v in current.items() if v)
    ):
        raise ValueError("handoff no longer reproduces, recover again")
    return tree, task


def certify(ledger, report_path, spec, repeat=2):
    """Replay a sealed proposal, base and full input pool on a second contract."""
    report = read_json(report_path)
    ws = ledger.ws
    if report["task"] != ws.key or report["winner"] is None or repeat < 1:
        raise ValueError("expected a solution report for this task and a positive repeat count")
    gate = Workspace(ws.repo, ws.state, ws.revision, spec)
    if gate.base != ws.base or gate.spec.get("requires", {}) != ws.spec.get("requires", {}):
        raise ValueError("gate must use the same editable paths and requirements")
    if gate.spec.get("checks") == ws.spec.get("checks") and gate.spec.get("probe") == ws.spec.get(
        "probe"
    ):
        raise ValueError("provide a separate gate command")
    patch = Path(report_path).with_name("solution.patch").read_bytes()
    tree = gate.apply(patch)
    if digest(patch) != report["patch_sha256"] or digest(tree) != report["tree"]:
        raise ValueError("solution bytes differ from the report")
    originals = sorted({s["tree"] for s in report["snapshots"]})
    if set(originals) != {s["tree"] for s in ledger.snapshots()}:
        raise ValueError("pool changed since recovery")

    def test(t):
        result = evaluate(gate, t)
        return {
            "tree": digest(t),
            "passed": None if result["error"] else result["passed"] == gate.target,
            "checks": result["checks"],
            "error": result["error"],
            "seconds": result["elapsed"],
        }

    negative = test(gate.base)
    controls = [test(ledger.tree(oid)) for oid in originals]
    outcomes = [test(tree) for _ in range(repeat)]
    passed = negative["passed"] is False and all(r["passed"] for r in outcomes)
    new = bool(
        passed
        and report["new_over_failed_pool"]
        and originals
        and digest(tree) not in originals
        and all(r["passed"] is False for r in controls)
    )
    # Restrict feedback to tested nominations. A nominated but unmeasured
    # proposal never becomes a training negative.
    votes = {}
    known = {r["mask"] for r in report["trace"] if r["passed"] is not None}
    for row in report["trace"]:
        why = row["decision"]
        if "nominations" in why:
            ctx = votes.setdefault(why["context"], {})
            for arm, mask in why["nominations"].items():
                if mask in known:
                    ctx[arm] = ctx.get(arm, False) or (passed and mask == report["winner"])
    return {
        "version": 1,
        "task": ws.key,
        "report": digest(report),
        "gate": gate.fingerprint(),
        "base": negative,
        "inputs": controls,
        "confirmations": outcomes,
        "passed": passed,
        "new_over_failed_pool": new,
        "votes": votes if new else {},
    }


def _select(plan, used, missing, remaining):
    options = []
    for i, agent in enumerate(plan):
        count = used.get(agent["name"], 0)
        if count >= agent["limit"] or agent["reserve_usd"] > remaining + 1e-9:
            continue
        overlap = len(set(agent.get("checks", [])) & set(missing))
        # Prefer an untried specialist. Declining utility lets an independent
        # worker take over when the contract is still unmet.
        utility = (1 + overlap) / (1 + count)
        options.append((-utility, agent["reserve_usd"], i, agent))
    return min(options)[3] if options else None


def drive(ledger, plan, *, policy=None):
    """Alternate recovery and explicit, prepaid-in-the-plan agent calls.

    Run IDs double as idempotency keys. Interrupted jobs require inspection.
    Reservation accounting controls scheduling, not vendor billing.
    """
    agents = plan["agents"]
    budget = plan["reserve_usd"]
    if (
        not agents
        or not math.isfinite(budget)
        or budget < 0
        or len({a["name"] for a in agents}) != len(agents)
    ):
        raise ValueError("expected distinct agent names and a nonnegative reservation limit")
    for a in agents:
        _check_command(a["argv"])
        if (
            not a["name"].strip()
            or type(a["limit"]) is not int
            or a["limit"] < 1
            or not 0 <= a["reserve_usd"] <= budget
            or not 0 < a["timeout"] <= 86400
            or set(a.get("checks", [])) - set(ledger.ws.names)
        ):
            raise ValueError("invalid agent limits or skills")
    prefix = "drive-" + digest(plan)[:16] + "/"
    used = {a["name"]: 0 for a in agents}
    costs = {a["name"]: a["reserve_usd"] for a in agents}
    reserved = 0.0
    for r in ledger.runs():
        if r["run"].startswith(prefix):
            if r["outcome"] is None or r["outcome"]["status"] == "interrupted":
                raise ValueError(
                    "interrupted external run, inspect effects before editing the plan"
                )
            used[r["agent"]] += 1
            reserved += costs[r["agent"]]
    history = []
    while True:
        result, out = recover(
            ledger, budget=plan.get("search_budget", 24), reuse=True, policy=policy
        )
        step = {"result": str(out), "status": result["status"]}
        history.append(step)
        if not result["residual"] or result["status"] == "inconclusive":
            break
        agent = _select(agents, used, result["residual"]["missing"], budget - reserved)
        if not agent:
            break
        tree, task = resume_point(ledger, out / "next.json")
        name = agent["name"]
        run = f"{prefix}{sum(used.values()) + 1}"
        reserved += agent["reserve_usd"]
        used[name] += 1
        step.update(agent=name, run=run)
        outcome = capture(
            ledger,
            run,
            agent["argv"],
            agent=name,
            timeout=agent["timeout"],
            tree=tree,
            task=task,
            inherit=agent.get("inherit", ()),
            interval=agent.get("interval", 0.25),
        )
        step["exit"] = outcome["exit"]
    return {
        "history": history,
        "reserved_usd": reserved,
        "calls": used,
        "solved": result["winner"] is not None or result["status"] == "already_passes",
    }
