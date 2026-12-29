"""Retrospective public-only checks of pools where every bounded search failed."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from mosaic.diagnosis import diagnose

from .evidence import require, sha
from .learned_order_check import PUBLIC, clock, elapsed, reconstruct
from .learned_order_inputs import Transfer
from .learned_order_report import published
from .learned_order_study import save


def missed(public):
    for group in public["cases"]:
        for job in group["jobs"]:
            if job["status"] == "searched" and all(
                run["answer"] is None for run in job["methods"].values()
            ):
                yield job


def observed(job):
    values = {}
    for run in job["methods"].values():
        for mask, passes in run["trace"]:
            require(values.setdefault(mask, passes) == passes != PUBLIC, "inconsistent public miss")
    return values


def validate(job, table):
    require(len(table) == 1 << len(job["keys"]) <= 1024, "incomplete table")
    require(all(type(v) is int and 0 <= v <= PUBLIC for v in table), "invalid score")
    require(all(table[m] == v for m, v in observed(job).items()), "changed public measurements")


def collect(public, output):
    """Score the entire worker edit space. Neither direction nor value is inferred."""
    begin = clock()
    rows, kernel = [], None
    for job in missed(public):
        name = job["name"]
        if kernel is None or name != kernel.name:
            kernel = Transfer(name)
            require(not kernel.private, "reserved examples")
        _, render = reconstruct(kernel, job)
        require(len(job["keys"]) <= 10, "unbounded replay")
        table = [kernel.measure(render(mask)) for mask in range(1 << len(job["keys"]))]
        validate(job, table)
        rows.append([name, job["seed"], table])
        print(name, job["seed"], len(table), flush=True)
    save(output, {"public": sha(public), "rows": rows, "time": elapsed(begin)})


def pools(public, result):
    require(sha(public) == result["public"], "different public panel")
    for job, (name, seed, table) in zip(missed(public), result["rows"], strict=True):
        require((name, seed) == (job["name"], job["seed"]), "different pool")
        validate(job, table)
        yield f"{name}/{seed}", job, table


def conflict(values, complete):
    """Check the proposed minimum independently of the code that found it."""
    report = diagnose(values, list(range(48)), complete)
    core = report["incompatible"]
    mask = sum(1 << i for i in core)
    results = set(values.values())
    require(core and all(mask & ~p for p in results), "unjustified incompatibility")
    require(
        values[report["witness"]].bit_count() == max(p.bit_count() for p in results)
        and all(not ((mask ^ (1 << i)) & ~values[report["drop_witnesses"][i]]) for i in core),
        "invalid witness",
    )
    # Every smaller set fits inside a set of one fewer check.
    for subset in combinations(range(48), len(core) - 1):
        required = sum(1 << i for i in subset)
        require(any(p & required == required for p in results), "smaller incompatibility exists")
    require(
        report["core_minimum_cardinality"]
        and len(report["missing"]) == 48 - max(p.bit_count() for p in results),
        "unverified minimum",
    )
    return report


def limits(public, result):
    totals = Counter()
    for _, job, table in pools(public, result):
        cached = observed(job)
        before = conflict(cached, False)
        totals["pools"] += 1
        totals["programs"] += len(table)
        totals["known"] += len(cached)
        totals["singleton_before"] += len(before["incompatible"]) == 1
        unseen = set(range(len(table))) - cached.keys()
        nearest = before["witness"]
        for key, origin in (("base", 0), ("witness", nearest)):
            order = sorted(unseen, key=lambda m: ((m ^ origin).bit_count(), m.bit_count(), m))
            hit = next((i for i, m in enumerate(order, 1) if table[m] == PUBLIC), None)
            for limit in (8, 32, 64):
                totals[f"{key}_{limit}"] += hit is not None and hit <= limit
                totals[f"{key}_{limit}_probes"] += min(limit, hit or len(order))
        # Exhaust all unmeasured masks within one or two toggles of any cached program.
        frontier = set(cached)
        for radius in (1, 2):
            for m in tuple(frontier):
                frontier.update(m ^ (1 << i) for i in range(len(job["keys"])))
            totals[f"radius_{radius}_new"] += len(frontier) - len(cached)
            totals[f"radius_{radius}_solved"] += any(table[m] == PUBLIC for m in frontier)
        if PUBLIC in table:
            totals["public_pass"] += 1
            totals["public_winners"] += table.count(PUBLIC)
            totals["singleton_resolved"] += len(before["incompatible"]) == 1
        else:
            report = conflict(dict(enumerate(table)), True)
            totals["no_public_pass"] += 1
            totals["singleton_after"] += len(report["incompatible"]) == 1
            totals["changed_incompatibility"] += report["incompatible"] != before["incompatible"]
            totals["closer"] += len(report["missing"]) < len(before["missing"])
            totals["missing_before"] += len(before["missing"])
            totals["missing_after"] += len(report["missing"])
    return totals


def task(public, result, name, output, reviewed):
    selected = [(row, scores) for tag, row, scores in pools(public, result) if tag == name]
    require(len(selected) == 1, "unknown pool")
    ((job, table),) = selected
    k = Transfer(job["name"])
    _, render = reconstruct(k, job)
    if PUBLIC in table:
        mask = table.index(PUBLIC)
        info = {"status": "passes public checks", "mask": mask}
    else:
        info = conflict(dict(enumerate(table)), True)
        mask = info["witness"]
        info.update(status="missing behavior", function=k.fn)
        info["examples"] = [
            {"index": i, "args": k.public[i][0], "expected": k.public[i][1][1]}
            for i in sorted(set(info["incompatible"]) | set(info["missing"]))
        ]
    source = render(mask)
    require(k.measure(source) == table[mask], "witness changed")
    info["pool"] = name
    info["goal"] = f"Make {k.fn} pass all 48 public examples, preserving the passing examples."
    info["check_reviewed"] = [
        "python3",
        "-B",
        "-m",
        "bench.learned_order_residual",
        "--task",
        name,
        "--check-reviewed",
        str(output or reviewed or "candidate.py"),
    ]
    if output:
        with output.open("x", encoding="utf-8") as stream:
            stream.write(source)
    if reviewed:
        # Runs caller-reviewed Python in this interpreter. There is no sandbox here.
        passes = k.measure(reviewed.read_text(encoding="utf-8"))
        info["passing"] = passes.bit_count()
        info["regressions"] = (table[mask] & ~passes).bit_count()
        info["failing"] = [i for i in range(48) if not passes & (1 << i)]
    return info


def verify(public, result):
    """Independently assemble edits through Mosaic and score the public examples."""
    from .distance_study import PATH, generate
    from .learned_order_study import space_for
    from .verify_experience import score

    kernel = None
    for tag, job, table in pools(public, result):
        if kernel is None or job["name"] != kernel.name:
            kernel = Transfer(job["name"])
            require(not kernel.private, "reserved examples")
        base, _, inputs, _ = generate(kernel, job["seed"])
        space = space_for(base, inputs)
        require(len(table) == 1 << len(space.items), "different edit space")
        for mask, expected in enumerate(table):
            require(score(space.render(mask)[PATH], kernel)[0] == expected, "different outcome")
        print(tag, len(table), "verified", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    run = cli.add_mutually_exclusive_group()
    run.add_argument("--collect", type=Path)
    run.add_argument("--verify", action="store_true")
    run.add_argument("--task", help="package/seed")
    files = cli.add_mutually_exclusive_group()
    files.add_argument("--write", type=Path, help="write the closest program to a new file")
    files.add_argument("--check-reviewed", type=Path, help="execute a trusted candidate locally")
    args = cli.parse_args()
    if not args.task and (args.write or args.check_reviewed):
        cli.error("choose --task to write or check a candidate")
    panel = published("public")
    if args.collect:
        collect(panel, args.collect)
    elif args.verify:
        verify(panel, published("residual"))
    elif args.task:
        info = task(panel, published("residual"), args.task, args.write, args.check_reviewed)
        print(json.dumps(info, indent=2, ensure_ascii=False))
        if info.get("failing"):
            raise SystemExit(1)
    else:
        print(json.dumps(limits(panel, published("residual")), indent=2))
