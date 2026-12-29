"""Compare search arms on the two pytest pools, before upstream test execution."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.workspace import _diff, canonical, digest

from .evidence import require
from .independent_pool_inputs import inputs, roster
from .independent_pool_search import propose
from .rebase import proposals

HERE = Path(__file__).parent.resolve()
PROBE = HERE / "independent_pool_probe.py"
PYTHON = os.environ.get("MOSAIC_LEGACY_PYTHON", "python3.9")
CHECKS = {
    "7205": ["binary", "binary_end", "text", "empty_text", "integer", "sequence", "missing"],
    "7571": ["untouched", "scope", "root", "named"],
}
EXTRA = ["change_twice", "several"]
BUDGET = 8
SEED = 378
CUSTOM = ("local", "peer", "local-style", "peer-style")
METHODS = (
    "select",
    "whole",
    "consensus",
    "greedy",
    "evolve",
    "additive",
    "paired",
    "frozen",
    "adaptive",
    "propagate",
    "compose",
    "rebase",
    *CUSTOM,
)


def clock():
    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.monotonic(), time.process_time() + c.ru_utime + c.ru_stime


def elapsed(t):
    return {k: round(y - x, 6) for k, x, y in zip(("wall", "cpu"), t, clock(), strict=True)}


def put(path, obj):
    with path.open("xb") as f:
        f.write(gzip.compress(canonical(obj).encode(), mtime=0))


def get(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def checked_command(command, root):
    env = {
        "PATH": os.defpath,
        "HOME": str(root),
        "LANG": "C.UTF-8",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "LC_ALL": "C",
        "TZ": "UTC",
    }
    p = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=300, check=False)
    if p.returncode:
        raise ValueError(
            f"runner failed with {p.returncode}: " + p.stderr.decode(errors="replace")[-1200:]
        )
    return json.loads(p.stdout)


def populate(root, files):
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)


def trial(number, tree, root, initial=False):
    start = clock()
    (path,) = tree
    (root / path).write_bytes(tree[path].encode())
    command = [PYTHON, "-ISBbb", str(PROBE), number, str(root / "src"), str(root / "deps")]
    out = checked_command(command + (["initial"] if initial else []), root)
    require((root / path).read_bytes() == tree[path].encode(), "checker modified source")
    names = CHECKS[number] + (EXTRA if number == "7571" else [])
    if "load" in out:
        return {"bits": 0, "load": out["load"], "time": elapsed(start)}
    checks = out["checks"]
    require(
        set(checks) == set(names) and all(type(v) is bool for v in checks.values()),
        "bad check vector",
    )
    bits = sum(1 << i for i, k in enumerate(names) if checks[k])
    return {"bits": bits, "errors": out["errors"], "time": elapsed(start)}


def plan(number, method, base, versions, files, measure):
    """Search only the public examples. The extended observations never enter ranking."""
    names = CHECKS[number]
    target = (1 << len(names)) - 1
    visited = {}
    probes = {}

    def run(tree):
        key = digest(tree)
        if key not in visited:
            visited[key] = tree
            probes[key] = measure(tree)["bits"] & target
        return probes[key]

    root = digest(base)
    run(base)
    for tree in versions.values():
        run(tree)
    require(target not in probes.values(), "a base or input already satisfies the public contract")
    start = len(probes)
    rule = None
    exhaustive = False
    if method in (*CUSTOM, "rebase", "select"):
        stream = ()
        if method == "rebase":
            stream = proposals(visited.copy(), probes.copy(), root, limit=BUDGET)
        elif method != "select":
            stream = propose(base, versions, files, method)
        for candidate, reason in stream:
            if run(candidate) == target:
                rule = reason
                break
            if len(probes) - start >= BUDGET:
                break
        chosen = min(probes, key=lambda k: (-probes[k].bit_count(), k))
    else:
        space = Space(
            base,
            list(versions.values()),
            propagate=method == "propagate",
            compose=method == "compose",
        )
        out = solve(
            space,
            names,
            lambda tree, _: {"passed": run(tree)},
            budget=BUDGET,
            seed=SEED,
            method="adaptive" if method in ("propagate", "compose") else method,
        )
        winner = out["winner"]
        chosen = digest(space.render(winner if winner is not None else out["residual"]["witness"]))
        exhaustive = out["exhaustive"]
        require(out["attempts"] == len(probes) - start, "accounting")
    return {
        "trials": list(probes)[start:],
        "selected": chosen,
        "public": probes[chosen] == target,
        "missing": [k for i, k in enumerate(names) if not probes[chosen] & (1 << i)],
        "enumerated": exhaustive,
        "rule": rule,
    }, visited


def difference(base, candidate):
    return "".join(
        "".join(_diff(p, base[p], candidate[p], False)) for p in base if base[p] != candidate[p]
    ).encode()


def compare(number, case, files, work, python):
    base = case["base"]
    positive = case["positive"]
    initial = {}
    cache = {}
    repeats = {}
    decisions = {}
    script = digest(PROBE.read_bytes())
    support = digest({path: digest(src) for path, src in files.items()})
    require(case["support"] == support, "changed support files")
    fingerprint = digest([number, support, script, python, sys.version])
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pytest-pool-") as tmp:
        root = Path(tmp).resolve()
        populate(root, files)

        def observe(tree, phase):
            key = digest(tree)
            path = work / f"{phase}-{key}.json.gz"
            if path.exists():
                saved = get(path)
                result = saved["result"]
                require(
                    saved["id"] == digest([fingerprint, key, phase, result]),
                    "stale or corrupted measurement",
                )
            else:
                result = trial(number, tree, root, phase == "initial")
                put(path, {"id": digest([fingerprint, key, phase, result]), "result": result})
                print(number, phase, key[:9], result["bits"], flush=True)
            return result

        for label, t in [("base", base), ("head", positive)]:
            initial[label] = observe(t, "initial")
        control = observe(positive, "control")
        mask = (1 << len(CHECKS[number])) - 1
        require(control["bits"] & mask == mask, "upstream control failed")

        def measured(tree):
            oid = digest(tree)
            if oid not in cache:
                cache[oid] = observe(tree, "search")
            return cache[oid]

        for method in METHODS:
            before = set(cache)
            start = clock()
            decision, trees = plan(number, method, base, case["inputs"], files, measured)
            cost = elapsed(start)
            for k in cache.keys() - before:
                for field in cost:
                    cost[field] = max(0, cost[field] - cache[k]["time"][field])
            choice = decision["selected"]
            if choice not in repeats:
                repeats[choice] = observe(trees[choice], "repeat")
                require(repeats[choice]["bits"] == cache[choice]["bits"], "changed repeat")
            decisions[method] = {
                **decision,
                "planning": cost,
                "patch": digest(difference(base, trees[choice])),
            }
        mutable = next(iter(base))
        require(
            all((root / p).read_bytes() == src for p, src in files.items() if p != mutable),
            "changed support",
        )
    return {
        "case": digest(case),
        "support": support,
        "pool": case["pool"],
        "base": digest(base),
        "positive": digest(positive),
        "initial": initial,
        "control": control,
        "checks": CHECKS[number],
        "observations": cache,
        "repeats": repeats,
        "decisions": decisions,
    }


def search(folder, dest):
    start = clock()
    require(not dest.exists(), "choose a new public record")
    python = subprocess.check_output(
        [PYTHON, "-ISB", "-c", "import sys;print(sys.version)"], text=True
    ).strip()
    data = roster()
    cases = {}
    for n, files, base, positive in inputs():
        case = data[n]
        require(case["base"] == base and case["positive"] == positive, "different source")
        cases[n] = compare(n, case, files, folder / n, python)
    result = {
        "python": python,
        "methods": METHODS,
        "budget": BUDGET,
        "seed": SEED,
        "cases": cases,
        "original_usd": None,
        "original_latency": None,
        "recovery_model_calls": 0,
        "total": elapsed(start),
    }
    put(dest, result)
    print(dest, digest(dest.read_bytes()), result["total"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    search(args.folder, args.dest)
