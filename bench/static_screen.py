"""Replay two historical panels and compare warnings against the measured outcomes."""

from __future__ import annotations

import argparse
import ast
import builtins
import json
import resource
import subprocess
import symtable
import sys
import tempfile
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve

from . import alignment_pool, fresh_pool
from .alignment_study import search
from .evidence import require, sha
from .rebase import proposals
from .study import patch
from .verify_fresh import RESULTS, read_gz, write

STUDIES = {"alignment": "alignment-public.json.gz", "fresh": "fresh-search.json.gz"}
TOOLS = ("compile", "symbols", "ruff")
OUTPUT = RESULTS / "static.json.gz"


def programs(group, case, study):
    panel = study["public"]
    fresh = group == "fresh"
    pool, base, inputs = (fresh_pool if fresh else alignment_pool).load(case)
    require(pool == study["identity"]["pool"], "changed inputs")
    obs = panel["measurements" if fresh else "observations"]
    sources = {sha(base): base, **inputs}
    proposed = {}
    checked = set()
    names = panel["names"]
    for label, decision in panel["methods"].items():
        trace = []

        def evaluate(tree, role, why=None, trace=trace):
            key = sha(tree)
            if key not in checked:
                require(
                    key in obs and sha(patch(base, tree)) == obs[key]["patch"], "unseen candidate"
                )
                checked.add(key)
            trace.append(key)
            if key not in sources:
                proposed[key] = tree
            return {"passed": obs[key]["bits"]}

        if not fresh:
            _, winner = search(label, base, inputs, names, evaluate)
            order = [row["tree"] for row in decision["trace"]]
        elif label in ("base", "relative"):
            values = {k: evaluate(v, "input")["passed"] for k, v in sources.items()}
            target = (1 << len(names)) - 1
            winner = next((k for k, bits in values.items() if bits == target), None)
            if winner is None:
                for tree, _ in proposals(sources, values, sha(base), alternate=label == "relative"):
                    if evaluate(tree, "search")["passed"] == target:
                        winner = sha(tree)
                        break
            order = decision["trace"]
        else:
            space = Space(base, list(inputs.values()))
            result = solve(space, names, evaluate, method=label, seed=378, budget=8, reduce=True)
            winner = sha(space.render(result["winner"])) if result["winner"] is not None else None
            order = decision["trace"]
        require(trace == order and winner == decision["winner"], f"{case} {label} drift")
    require(proposed.keys() == obs.keys() - sources.keys(), "missing proposal")
    return base, proposed


def fails(text):
    try:
        compile(text, "<proposal>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError):
        return True
    return False


def missing(text):
    """Global loads with no static definition, excluding wildcard imports."""
    table = symtable.symtable(text, "<proposal>", "exec")
    if any(isinstance(n, ast.alias) and n.name == "*" for n in ast.walk(ast.parse(text))):
        return set()
    bound = set(vars(builtins)) | {"__file__", "__cached__", "__builtins__"}
    bound.update(n.get_name() for n in table.get_symbols() if n.is_assigned() or n.is_imported())
    pending = [table]
    result = set()
    while pending:
        scope = pending.pop()
        pending.extend(scope.get_children())
        result.update(
            n.get_name()
            for n in scope.get_symbols()
            if n.is_referenced() and n.is_global() and n.get_name() not in bound
        )
    return result


def lint(files):
    reports = defaultdict(set)
    with tempfile.TemporaryDirectory(prefix="mosaic-static-") as tmp:
        root = Path(tmp).resolve()
        paths = {}
        for i, (key, text) in enumerate(files.items()):
            path = root / f"trial_{i}.py"
            path.write_bytes(text.encode())
            paths[path] = key
        reply = subprocess.run(
            [
                "ruff",
                "check",
                "--isolated",
                "--no-cache",
                "--select",
                "F821,F823",
                "--output-format",
                "json",
                "--target-version",
                "py314",
                str(root),
            ],
            capture_output=True,
            check=False,
            timeout=300,
        )
        require(reply.returncode in (0, 1), "Ruff did not finish")
        for msg in json.loads(reply.stdout):
            require(msg["code"] in ("F821", "F823", "invalid-syntax"), "unexpected diagnostic")
            reports[paths[Path(msg["filename"])]].add((msg["code"], msg["message"]))
    return reports


def cost():
    u = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.monotonic(), time.process_time() + u.ru_utime + u.ru_stime


def elapsed(start):
    now = cost()
    return {"seconds": now[0] - start[0], "cpu": now[1] - start[1]}


def screen(base, proposals):
    reports = {k: [] for k in proposals}
    if not proposals:
        return {"flags": {}, "costs": {}}
    files = {}
    for name, text in base.items():
        require(name.endswith(".py") and text is not None, "non-Python input")
        files[None, name] = text
    for key, tree in proposals.items():
        for name, text in tree.items():
            if text != base[name]:
                files[key, name] = text
    prices = {}
    start = cost()
    broken = {pair for pair, text in files.items() if fails(text)}
    prices["compile"] = elapsed(start)
    require(not any(k is None for k, p in broken), "cannot compile base")
    start = cost()
    usage = {key: missing(text) for key, text in files.items() if key not in broken}
    prices["symbols"] = elapsed(start)
    start = cost()
    warnings_by_file = lint(files)
    prices["ruff"] = elapsed(start)
    for k, p in files:
        if k is None:
            continue
        if (k, p) in broken:
            reports[k].extend(TOOLS)
            continue
        if usage[k, p] - usage[None, p]:
            reports[k].append("symbols")
        if warnings_by_file[k, p] - warnings_by_file[None, p]:
            reports[k].append("ruff")
    return {"flags": {k: sorted(set(v)) for k, v in reports.items()}, "costs": prices}


def measure():
    result = {
        "python": sys.version.split()[0],
        "ruff": subprocess.check_output(["ruff", "--version"], text=True).strip(),
        "rows": {},
    }
    for group, file in STUDIES.items():
        for case, pair in read_gz(RESULTS / file).items():
            start = cost()
            base, trees = programs(group, case, pair)
            setup = elapsed(start)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                data = screen(base, trees)
            result["rows"][case] = {"reconstruction": setup, "source": sha(pair), **data}
            print(
                group,
                case,
                len(trees),
                Counter(k for row in data["flags"].values() for k in row),
                flush=True,
            )
    return result


def summary(data):
    totals = {}
    seen = set()
    for group, file in STUDIES.items():
        counts = {n: Counter() for n in TOOLS}
        for case, study in read_gz(RESULTS / file).items():
            panel = study["public"]
            original = panel if group == "fresh" else study["identity"]["pool"]
            obs = panel["measurements" if group == "fresh" else "observations"]
            ids = set(obs) - {original["base"], *original["inputs"]}
            target = (1 << len(panel["names"])) - 1
            record = data["rows"][case]
            seen.add(case)
            flags = record["flags"]
            costs = record["costs"]
            require(
                record["source"] == sha(study)
                and flags.keys() == ids
                and set(costs) == (set(TOOLS) if ids else set()),
                "different cohort",
            )
            for key, tags in flags.items():
                require(tags == sorted(set(tags)) and set(tags) <= set(TOOLS), "bad warning")
                require("compile" not in tags or set(tags) == set(TOOLS), "lost compiler error")
                row = obs[key]
                for tool, count in counts.items():
                    count.update(
                        trials=1,
                        unavailable=int(row["bits"] is None),
                        hits=int(row["bits"] == target),
                    )
                    if tool not in tags:
                        continue
                    if row["bits"] is None:
                        count.update(caught=1, seconds=row["elapsed"], cpu=row["cpu"])
                    else:
                        count.update(
                            available=1,
                            public_hits=int(row["bits"] == target),
                            available_seconds=row["elapsed"],
                            available_cpu=row["cpu"],
                        )
            if ids:
                for tool, count in counts.items():
                    for part in {"compile", tool}:
                        values = costs[part]
                        require(values["seconds"] >= 0 and values["cpu"] >= 0, "warning costs")
                        count.update(analysis=values["seconds"], analysis_cpu=values["cpu"])
        totals[group] = counts
    require(seen == data["rows"].keys(), "extra issue")
    return totals


def first_batch(data, limit):
    """Schedule first proposals only. They depend on no later observations.

    Marginal probabilities give exact means for a random order within
    each priority tier. The program budget never changes.
    """
    cohorts = {}
    for group, file in STUDIES.items():
        charges = {label: Counter() for label in ("uniform", *TOOLS)}
        for case, study in read_gz(RESULTS / file).items():
            panel = study["public"]
            flags = data["rows"][case]["flags"]
            obs = panel["measurements" if group == "fresh" else "observations"]
            first = set()
            for decision in panel["methods"].values():
                for row in decision["trace"]:
                    k = row["tree"] if isinstance(row, dict) else row
                    if k in flags:
                        first.add(k)
                        break
            for label, counts in charges.items():
                remaining = limit
                for warn in (False, True):
                    tier = sorted(k for k in first if (label in flags[k]) == warn)
                    if not tier or not remaining:
                        continue
                    take = min(len(tier), remaining)
                    remaining -= take
                    weight = take / len(tier)
                    for k in tier:
                        record = obs[k]
                        counts.update(
                            trials=weight,
                            unavailable=weight * (record["bits"] is None),
                            public=weight * (record["bits"] == (1 << len(panel["names"])) - 1),
                            seconds=weight * record["elapsed"],
                            cpu=weight * record["cpu"],
                        )
        cohorts[group] = charges
    return cohorts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measure", action="store_true")
    p.add_argument("--file", type=Path, default=OUTPUT)
    args = p.parse_args()
    data = measure() if args.measure else read_gz(args.file)
    print(data["python"], data["ruff"])
    if args.file == OUTPUT and not args.measure:
        pilot = read_gz(RESULTS / "static-pilot.json.gz")
        summary(pilot)
        require(
            all(r["flags"] == pilot["rows"][k]["flags"] for k, r in data["rows"].items()),
            "warnings changed",
        )
        for label, run in (("pilot", pilot), ("final", data)):
            print(
                label,
                "reconstruction",
                {
                    unit: round(sum(r["reconstruction"][unit] for r in run["rows"].values()), 2)
                    for unit in ("seconds", "cpu")
                },
            )
    for group, counts in summary(data).items():
        for label, values in counts.items():
            print(group, label, {k: round(x, 2) for k, x in values.items()})
    for limit in (1, 3):
        for group, methods in first_batch(data, limit).items():
            for name, row in methods.items():
                print("batch", limit, group, name, {k: round(x, 3) for k, x in row.items()})
    if args.measure:
        write(args.file, data)


if __name__ == "__main__":
    main()
