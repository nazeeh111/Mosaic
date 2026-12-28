"""Compare three changes to failed source on a public development panel."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from mosaic.edits import Space

from .evidence import read, require, sha
from .fresh_gate import checkout, methods, outcome
from .fresh_pool import HERE, ROOT, TASKS, load
from .fresh_search import run, run_candidate
from .project_edits import project
from .rebase import parses
from .study import atomic, patch
from .verify_fresh import PLANS, RESULTS, read_gz, validate_public

ARMS = ("guided", "lift", "drop")


def candidates(base, inputs, initial, target, mode):
    space = Space(base, list(inputs.values()))
    by_mask = {0: sha(base), **dict(zip(space.originals, inputs, strict=True))}
    observed = {m: initial[k]["bits"] for m, k in by_mask.items()}
    seen = set(by_mask.values())
    for tree, origin, operation in project(space, observed, target, mode):
        key = sha(tree)
        if key in seen or not parses(tree):
            continue
        seen.add(key)
        yield tree, {"tree": key, "sources": [by_mask[m] for m in origin], "operation": operation}


def prepare(case, data, folder):
    folder.mkdir(parents=True, exist_ok=True)
    _, base, inputs = load(case)
    r = data[case]["public"]
    require(list(inputs) == r["inputs"] and sha(base) == r["base"], "different pool")
    t = (1 << len(r["names"])) - 1
    selected = next((k for k in inputs if r["measurements"][k]["bits"] == t), None)
    plan = {
        "source": sha(r),
        "version": sha((HERE / "project_edits.py").read_bytes()),
        "runner": sha(Path(__file__).read_bytes()),
        "target": t,
        "selected": selected,
        "arms": {},
    }
    for arm in ARMS:
        start = time.monotonic()
        orders = []
        if not selected:
            for tree, step in candidates(base, inputs, r["measurements"], t, arm):
                k = step["tree"]
                orders.append(step)
                atomic(folder / ("tree-" + k + ".json"), tree)
                (folder / (k + ".patch")).write_bytes(patch(base, tree))
                if len(orders) == 4:
                    break
        plan["arms"][arm] = {"seconds": time.monotonic() - start, "order": orders}
        print(case, arm, [(s["tree"][:8], s["operation"]) for s in orders], flush=True)
    atomic(folder / "plan.json", plan)


def measure(case, data, folder):
    plan = read(folder / "plan.json")
    _, base, inputs = load(case)
    r = data[case]["public"]
    require(
        plan["source"] == sha(r)
        and plan["runner"] == sha(Path(__file__).read_bytes())
        and plan["version"] == sha((HERE / "project_edits.py").read_bytes()),
        "changed trial",
    )
    root = ROOT / case / "source"
    arms = {}
    records = {}
    for arm, spec in plan["arms"].items():
        choice = plan["selected"]
        trace = []
        for step in spec["order"]:
            key = step["tree"]
            tree = read(folder / ("tree-" + key + ".json"))
            require(
                sha(tree) == key and patch(base, tree) == (folder / (key + ".patch")).read_bytes(),
                "changed proposal",
            )
            path = folder / ("public-" + key + ".json")
            if key in r["measurements"]:
                record = r["measurements"][key]
            else:
                if not path.exists():
                    start = time.monotonic()
                    result = run_candidate(
                        root, base, tree, lambda: run(case, root, HERE / "fresh_checks.py")
                    )
                    result["elapsed"] = time.monotonic() - start
                    if "checks" in result:
                        checks = result["checks"]
                        require(
                            sorted(checks) == r["names"]
                            and all(type(v) is bool for v in checks.values()),
                            "incomplete response",
                        )
                        result["bits"] = sum(1 << i for i, n in enumerate(r["names"]) if checks[n])
                    else:
                        result["bits"] = None
                    atomic(path, result)
                record = read(path)
            require(record["tree"] == key, "wrong tree")
            records[key] = {k: v for k, v in record.items() if k != "tail"}
            trace.append(key)
            if record["bits"] == plan["target"]:
                choice = key
                break
        arms[arm] = {"trace": trace, "winner": choice}
        print(case, arm, len(trace), choice and choice[:8], flush=True)
    withdrawals = {}
    for step in plan["arms"]["guided"]["order"][: len(arms["guided"]["trace"])]:
        if step["tree"] != arms["guided"]["winner"]:
            continue
        for key in step["sources"]:
            smaller = {k: t for k, t in inputs.items() if k != key}
            start = time.monotonic()
            pool = [
                why["tree"]
                for _, why in candidates(base, smaller, r["measurements"], plan["target"], "guided")
            ]
            withdrawals[key] = {"seconds": time.monotonic() - start, "nominees": pool}
    atomic(
        folder / "sealed.json",
        {"plan": plan, "arms": arms, "observations": records, "withdrawals": withdrawals},
    )


def grade(case, folder):
    seal = read(folder / "sealed.json")
    _, base, inputs = load(case)
    primary = read(ROOT / case / "public" / "sealed.json")
    require(sha(primary) == seal["plan"]["source"], "changed source")
    for key in sorted({d["winner"] for d in seal["arms"].values() if d["winner"]}):
        if key in inputs or key in {d["winner"] for d in primary["methods"].values()}:
            print(case, key[:8], "common grade", flush=True)
            continue
        tree = read(folder / ("tree-" + key + ".json"))
        require(sha(tree) == key, "changed bytes")
        for label in ("gate", "repeat"):
            path = folder / (label + "-" + key + ".json")
            if not path.exists():
                start = time.monotonic()
                with checkout(case) as root:
                    require(methods(case, root) == PLANS[case], "method drift")
                    checkout_seconds = time.monotonic() - start
                    record = outcome(root, case, PLANS[case], base, tree)
                    record["elapsed"] = time.monotonic() - start - checkout_seconds
                    record["checkout"] = checkout_seconds
                    atomic(path, record)
            record = read(path)
            require(key == record["tree"], "different program")
            print(
                case,
                label,
                key[:8],
                len(record.get("passed", {})),
                record.get("failed"),
                record.get("error"),
                flush=True,
            )
            if record.get("error") or record["failed"]:
                break


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("prepare", "measure", "grade"))
    p.add_argument("--out", type=Path, default=ROOT / "projected")
    args = p.parse_args()
    data = read_gz(RESULTS / "fresh-search.json.gz")
    validate_public(data)
    if args.stage == "grade":
        require(all((args.out / c / "sealed.json").exists() for c in TASKS), "unsealed")
    for case in TASKS:
        folder = args.out / case
        if args.stage == "prepare":
            require(not (folder / "plan.json").exists(), "use a fresh directory")
            prepare(case, data, folder)
        elif args.stage == "measure":
            if not (folder / "sealed.json").exists():
                measure(case, data, folder)
        else:
            grade(case, folder)


if __name__ == "__main__":
    main()
