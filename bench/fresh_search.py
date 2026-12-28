"""Run the frozen five-issue public search. No hidden tests or reference patches."""

from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.workspace import digest

from .evidence import read, require
from .fresh_pool import HERE, ROOT, TASKS, load
from .native import apply_bytes, python
from .rebase import proposals
from .sources import DATA
from .study import atomic, patch

ARMS = (
    "adaptive",
    "paired",
    "whole",
    "greedy",
    "consensus",
    "additive",
    "evolve",
    "random",
    "base",
    "relative",
)
CAP = 8


def run(case, root, script, request=None):
    command = [python(case), "-IB", str(script)]
    env = {"HOME": str(root), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "TZ": "UTC"}
    if request is None:
        command += [case, str(DATA / "deps")]
    start = time.monotonic()
    prev = resource.getrusage(resource.RUSAGE_CHILDREN)
    try:
        reply = subprocess.run(
            command,
            cwd=root,
            capture_output=True,
            check=False,
            env=env,
            input=json.dumps(request).encode(),
            timeout=1200,
        )
    except subprocess.TimeoutExpired:
        result = {"error": "timeout"}
    else:
        try:
            if reply.returncode != 0:
                raise ValueError("child exited")
            result = json.loads(reply.stdout)
        except ValueError:
            result = {
                "error": "no valid response",
                "exit": reply.returncode,
                "tail": reply.stderr.decode(errors="replace")[-2400:],
            }
        result["log"] = digest([digest(reply.stdout), digest(reply.stderr)])
    spent = resource.getrusage(resource.RUSAGE_CHILDREN)
    result["seconds"] = time.monotonic() - start
    result["cpu"] = spent.ru_utime + spent.ru_stime - prev.ru_utime - prev.ru_stime
    return result


def run_candidate(root, base, tree, observe):
    def current():
        return {p: (root / p).read_bytes().decode() for p in base}

    require(current() == base, "base drift")
    diff = patch(base, tree)
    try:
        if diff:
            apply_bytes(root, diff)
        require(current() == tree, "changed Git application")
        result = observe()
        require(current() == tree, "edited during execution")
        return {**result, "tree": digest(tree), "patch": digest(diff)}
    finally:
        for p, text in base.items():
            (root / p).write_bytes(text.encode())


def measure(case, base, inputs, folder):
    root = ROOT / case / "source"
    controls = [base, *inputs.values()]
    observed = {}
    trees = {}
    names = []

    def query(tree):
        key = digest(tree)
        if key in observed:
            return observed[key]["bits"]
        path = folder / (key + ".json")
        if not path.exists():
            start = time.monotonic()
            result = run_candidate(
                root, base, tree, lambda: run(case, root, HERE / "fresh_checks.py")
            )
            result["elapsed"] = time.monotonic() - start
            checks = result.get("checks", {})
            if not names:
                require(checks and False in checks.values(), "unusable negative control")
                names.extend(sorted(checks))
            if checks:
                require(
                    sorted(checks) == names and all(type(x) is bool for x in checks.values()),
                    "changed contract",
                )
            result["bits"] = (
                sum(1 << i for i, name in enumerate(names) if checks.get(name)) if checks else None
            )
            atomic(path, result)
            print(
                case,
                key[:8],
                result["bits"],
                round(result["seconds"], 1),
                result.get("error", ""),
                flush=True,
            )
        row = read(path)
        if not names:
            names.extend(sorted(row["checks"]))
        require(row["tree"] == key and row["patch"] == digest(patch(base, tree)), "drift")
        observed[key] = row
        trees[key] = tree
        return row["bits"]

    for t in controls:
        query(t)
    full = (1 << len(names)) - 1
    known = {digest(t): t for t in controls}
    initial = {k: observed[k]["bits"] for k in known}
    base_id = digest(base)
    decisions = {}
    for label in ARMS:
        trace = []
        plan = []
        waits = 0.0

        def evaluate(tree, role, trace=trace):
            nonlocal waits
            start = time.monotonic()
            value = query(tree)
            trace.append(digest(tree))
            waits += time.monotonic() - start
            return {"passed": value}

        start = time.monotonic()
        if label in ("base", "relative"):
            trace.extend(known)
            winner = next((k for k, x in initial.items() if x == full), None)
            if winner is None:
                for proposal, why in proposals(
                    known, initial, base_id, alternate=label == "relative", limit=CAP
                ):
                    plan.append(why)
                    if evaluate(proposal, "search")["passed"] == full:
                        winner = digest(proposal)
                        break
            status = (
                "selected"
                if winner in known
                else "recovered"
                if winner
                else "budget"
                if len(plan) == CAP
                else "no_proposal"
            )
        else:
            space = Space(base, list(inputs.values()))
            result = solve(space, names, evaluate, method=label, seed=378, budget=CAP, reduce=True)
            winner = (
                digest(space.render(result["winner"])) if result["winner"] is not None else None
            )
            status = result["status"]
            plan = [r["decision"] for r in result["trace"] if r["role"] in ("search", "reduce")]
        elapsed = time.monotonic() - start - waits
        require(
            trace[: len(known)] == list(known)
            and len(trace) == len(set(trace))
            and len(trace) <= len(known) + CAP,
            "different observations",
        )
        require(winner is None or observed[winner]["bits"] == full, "unsupported nomination")
        decisions[label] = {
            "winner": winner,
            "status": status,
            "trace": trace,
            "plan": plan,
            "planning": elapsed,
        }
        print(case, label, status, len(trace) - len(known), flush=True)
    for d in decisions.values():
        if key := d["winner"]:
            atomic(folder / ("answer-" + key + ".json"), trees[key])
    return {
        "base": base_id,
        "inputs": list(inputs),
        "names": names,
        "measurements": {
            k: {n: v for n, v in r.items() if n != "tail"} for k, r in observed.items()
        },
        "methods": decisions,
    }


def main():
    for case in sys.argv[1:] or TASKS:
        folder = ROOT / case / "public"
        folder.mkdir(exist_ok=True)
        pool, base, inputs = load(case)
        identity = {
            "task": TASKS[case],
            "pool": pool,
            "base": digest(base),
            "seed": 378,
            "budget": CAP,
            "python": subprocess.check_output([python(case), "--version"], text=True).strip(),
            "files": {
                f.name: digest(f.read_bytes())
                for f in [
                    Path(__file__),
                    HERE / "rebase.py",
                    HERE / "fresh_checks.py",
                    HERE / "fresh_pool.py",
                    *sorted((HERE.parent / "mosaic").glob("*.py")),
                ]
            },
        }
        state = folder / "identity.json"
        if not state.exists():
            atomic(state, identity)
        require(read(state) == identity, "different public experiment")
        target = folder / "sealed.json"
        if target.exists():
            require(read(target)["identity"] == digest(identity), "wrong seal")
            continue
        result = measure(case, base, inputs, folder)
        atomic(target, {"identity": digest(identity), **result})


if __name__ == "__main__":
    main()
