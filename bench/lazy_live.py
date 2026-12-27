"""Measure both profiling policies on new native processes, including unsuccessful search."""

from __future__ import annotations

import argparse
import subprocess
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.workspace import digest

from .evidence import read, require, save
from .exposure import earlier
from .lazy import materialize
from .native import python
from .partition_study import HERE, TASKS, checkout, fetch, get_tree, invoke, restore
from .sources import DATA
from .study import atomic

CASE = "11885"
ORDER = ("eager", "on-demand", "on-demand", "eager")


def trial(folder, identity, policy, fixture, public, labels):
    folder.mkdir(exist_ok=True, parents=True)
    seal = digest([identity, policy])
    finished = folder / "result.json"
    if finished.exists():
        report = read(finished)
        require(report["pin"] == seal, "changed completed trial")
        return report
    # Independent parse caches and a fresh SQLite database in each test process.
    space = Space(fixture.base, [fixture.render(m) for m in fixture.originals])
    calls = []
    saved = False
    with checkout(CASE) as root:
        require(get_tree(root, CASE) == space.base, "wrong checkout")

        def execute(tree, role):
            nonlocal saved
            key = digest(tree)
            path = folder / f"{len(calls):02d}.json"
            if not path.exists():
                config = {"names": labels}
                if role == "profile":
                    config["coverage"] = list(tree)
                restore(root, tree)
                try:
                    raw = invoke(CASE, root, config)
                    require(get_tree(root, CASE) == tree, "source drift")
                finally:
                    restore(root, space.base)
                atomic(path, {"pin": seal, "tree": key, "role": role, "data": raw})
            else:
                saved = True
            item = read(path)
            require(
                (item["pin"], item["tree"], item["role"]) == (seal, key, role), "changed request"
            )
            raw = item["data"]
            require(
                not raw.get("error") and not raw.get("skipped") and sorted(raw["passed"]) == public,
                f"ungraded invocation {path.name}",
            )
            value = sum(1 << i for i, name in enumerate(public) if raw["passed"][name])
            record = {
                "tree": key,
                "role": role,
                "passed": value,
                "cpu": raw["cpu"],
                "seconds": raw["seconds"],
            }
            if role == "profile":
                record["hits"] = digest(raw["profile"])
            calls.append(record)
            print(
                folder.name,
                policy,
                len(calls),
                role,
                key[:7],
                value,
                round(raw["seconds"], 2),
                flush=True,
            )
            return value, raw.get("profile")

        def profile(tree, passed):
            seen, hits = execute(tree, "profile")
            require(seen == passed and hits is not None, "instrumentation drift")
            return hits

        def measure(tree, role):
            return {"passed": execute(tree, role)[0]}

        start = time.monotonic()
        result = solve(
            space,
            public,
            measure,
            budget=1,
            seed=378,
            coverage=profile,
            eager_profiles=policy == "eager",
        )
        elapsed = time.monotonic() - start
    row = {
        "pin": seal,
        "policy": policy,
        "calls": calls,
        "search_wall": None if saved else elapsed,
        "invocation_seconds": sum(c["seconds"] for c in calls),
        "child_cpu": sum(c["cpu"] for c in calls),
        "outcome": {
            k: result[k] for k in ("attempts", "status", "residual", "winner", "exhaustive")
        },
        "trace": digest(result["trace"]),
    }
    atomic(finished, row)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DATA / "lazy" / "live")
    args = parser.parse_args()
    supplied, _, report = fetch(CASE)
    public = earlier(CASE)["public"]
    labels = sorted(report["FAIL_TO_PASS"]["success"] + report["PASS_TO_PASS"]["failure"])
    source = read(DATA / "influence" / CASE / "results.json")
    terminal = DATA / "regression-states" / "verified" / f"{CASE}.patch"
    require(terminal.read_bytes() == supplied, "terminal drift")
    fixture = materialize(CASE, TASKS[CASE], source, DATA / "influence", terminal)
    scripts = [
        Path(__file__),
        HERE / "lazy.py",
        HERE / "partition_study.py",
        HERE / "partition_driver.py",
        *sorted((HERE.parent / "mosaic").glob("*.py")),
    ]
    pin = {
        "case": CASE,
        "study": digest(source),
        "public": public,
        "scripts": {s.name: digest(s.read_bytes()) for s in scripts},
        "python": subprocess.check_output([python(CASE), "--version"], text=True).strip(),
    }
    trials = [
        trial(args.root / str(i), pin, policy, fixture, public, labels)
        for i, policy in enumerate(ORDER)
    ]
    require(
        all(
            t["trace"] == trials[0]["trace"] and t["outcome"] == trials[0]["outcome"]
            for t in trials
        ),
        "search disagreement",
    )
    for t in trials:
        for call in t["calls"]:
            key = ("profile-" if call["role"] == "profile" else "probe-") + call["tree"]
            other = source["evidence"][key]
            value = sum(1 << i for i, name in enumerate(public) if other["passed"][name])
            require(
                call["passed"] == value and call.get("hits") == other.get("profile_hash"),
                "historical drift",
            )
    save(args.root / "summary.json", {"pin": pin, "trials": trials, "recovery_model_calls": 0})


if __name__ == "__main__":
    main()
