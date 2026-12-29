"""Run seven public Django checks on one archived pool and fixed-budget alternatives."""

from __future__ import annotations

import argparse
import ast
import gzip
import json
import os
import resource
import subprocess
import time
import warnings
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.propagation import _span
from mosaic.search import METHODS
from mosaic.workspace import canonical

from .evidence import require, sha
from .fallback import bodies, proposals
from .fallback_pool import CASE, LOCK, load
from .native import DATA, HERE, checkout, python, read
from .rebase import proposals as rebase
from .sources import apply
from .study import atomic, patch

NAMES = ["format", "explicit", "prefix", "groups", "default", "ordinary", "disabled"]
ALL = (1 << len(NAMES)) - 1
BUDGET = 12
ARMS = ("select", *METHODS, "rebase", "single", "agreement")
CHECK = HERE / "fixtures/fallback_labels.py"


def tick():
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.perf_counter(), time.process_time() + children.ru_utime + children.ru_stime


def elapsed(start):
    return [round(b - a, 6) for b, a in zip(tick(), start, strict=True)]


def store(path, record):
    with path.open("xb") as out:
        out.write(gzip.compress(canonical(record).encode(), mtime=0))


def fixture(root, kind):
    argv = [python(CASE), "-I", "-B", str(CHECK), str(root), str(DATA / "deps"), kind]
    p = subprocess.run(
        argv,
        cwd=root,
        capture_output=True,
        check=False,
        timeout=360,
        env={"LANG": "C", "PATH": os.defpath, "HOME": str(root), "TZ": "UTC", "LC_ALL": "C"},
    )
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[-1200:])
    return json.loads(p.stdout)


def place(root, tree):
    for name, text in tree.items():
        (root / name).write_bytes(text.encode())
    require(read(root, CASE) == tree, "incorrect editable bytes")


def probe(root, tree):
    start = tick()
    place(root, tree)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            for name, text in tree.items():
                compile(text, name, "exec", dont_inherit=True)
    except (SyntaxError, ValueError):
        return [0, ["syntax"], *elapsed(start)]
    answer = fixture(root, "public")
    flags = answer["checks"]
    require(
        read(root, CASE) == tree
        and list(flags) == NAMES
        and all(type(q) is bool for q in flags.values()),
        "invalid public observation",
    )
    score = sum(1 << i for i, name in enumerate(NAMES) if flags[name])
    return [score, answer["errors"], *elapsed(start)]


def one(base, inputs):
    """Delete an old fallback after 'or' in a single file. Keep the rest of that submission."""
    for path, text in base.items():
        old = {
            key: ast.dump(body[0].value)
            for key, _, body in bodies(text)
            if len(body) == 1 and isinstance(body[0], ast.Return) and body[0].value is not None
        }
        for oid, tree in sorted(inputs.items()):
            source = tree[path]
            if source == text:
                continue
            for key, _, body in bodies(source):
                if key not in old or len(body) != 1 or not isinstance(body[0], ast.Return):
                    continue
                node = body[0].value
                if not (
                    isinstance(node, ast.BoolOp)
                    and isinstance(node.op, ast.Or)
                    and len(node.values) == 2
                    and ast.dump(node.values[-1]) == old[key]
                ):
                    continue
                a, b = _span(source, node)
                first, end = _span(source, node.values[0])
                yield tree | {path: source[:a] + source[first:end] + source[b:]}, {"source": oid}


def choose(method, base, inputs, measure):
    """Give each policy only its own measured outcomes."""
    seen = {}
    plans = {}
    waiting = [0.0, 0.0]
    start = tick()

    def observe(tree):
        oid = sha(tree)
        before = tick()
        verdict = measure(oid, tree)
        for i, spent in enumerate(elapsed(before)):
            waiting[i] += spent
        seen[oid] = verdict
        return verdict

    first = sha(base)
    known = {first: base, **inputs}
    if method in METHODS:
        space = Space(base, list(inputs.values()))
        result = solve(
            space,
            NAMES,
            lambda t, role: {"passed": observe(t)},
            budget=BUDGET,
            seed=378,
            method=method,
        )
        require([r["tree"] for r in result["trace"]] == list(seen), "trace mismatch")
        require(result["attempts"] == len(seen) - len(known), "trial accounting")
    else:
        for tree in known.values():
            observe(tree)
        stream = ()
        if method == "rebase":
            stream = rebase(known, dict(seen), first, limit=BUDGET)
        elif method == "single":
            stream = one(base, inputs)
        elif method == "agreement":
            stream = proposals(base, inputs)
        elif method != "select":
            raise ValueError(method)
        if ALL not in seen.values():
            for tree, why in stream:
                key = sha(tree)
                if key in seen:
                    continue
                plans[key] = why
                if observe(tree) == ALL or len(seen) == len(known) + BUDGET:
                    break
    winner = max(seen, key=lambda k: seen[k].bit_count())
    return {
        "trials": list(seen),
        "best": winner,
        "details": plans,
        "planning": [round(max(0, a - b), 6) for a, b in zip(elapsed(start), waiting, strict=True)],
    }


def collect(base, inputs, root, work):
    env = sha(
        [
            LOCK["tasks"][CASE],
            sha(CHECK.read_bytes()),
            sha((HERE / "expansion_checks.py").read_bytes()),
            sha((HERE / "probes.py").read_bytes()),
            sha(Path(python(CASE)).read_bytes()),
        ]
    )
    programs = {}
    measurements = {}

    def lookup(key, tree, *, repeat=False):
        path = work / f"{key}{'-repeat' if repeat else ''}.json"
        if path.exists():
            record = json.loads(path.read_bytes())
            require(
                record["env"] == env
                and record["tree"] == key
                and record["id"] == sha([env, key, record["result"], repeat]),
                "changed prior observation",
            )
            return record["result"]
        rec = probe(root, tree)
        atomic(path, {"env": env, "tree": key, "result": rec, "id": sha([env, key, rec, repeat])})
        print("recheck" if repeat else "probe", key[:12], rec, flush=True)
        return rec

    def measure(key, tree):
        if key not in programs:
            programs[key] = tree
            measurements[key] = lookup(key, tree)
        return measurements[key][0]

    plans = {}
    for m in ARMS:
        plans[m] = choose(m, base, inputs, measure)
        best = plans[m]["best"]
        print(
            m,
            len(plans[m]["trials"]) - len(inputs) - 1,
            best[:12],
            measurements[best][0],
            flush=True,
        )
    repeats = {}
    for key in dict.fromkeys(p["best"] for p in plans.values()):
        encoded = patch(base, programs[key])
        if encoded:
            require(apply(base, encoded.decode()) == programs[key], "export changed bytes")
        repeated = lookup(key, programs[key], repeat=True)
        require(repeated[:2] == measurements[key][:2], "public replay changed")
        repeats[key] = {"patch": sha(encoded), "result": repeated}
    return {
        "base": sha(base),
        "inputs": list(inputs),
        "environment": env,
        "checks": NAMES,
        "budget": BUDGET,
        "observations": measurements,
        "methods": plans,
        "confirm": repeats,
        "recovery_model_calls": 0,
        "original_seconds": None,
        "original_usd": None,
    }


def trial(work):
    start = tick()
    dest = work / "public.json.gz"
    require(not dest.exists(), "completed publication already present")
    work.mkdir(parents=True, exist_ok=True)
    base, inputs, records = load()
    with checkout(CASE, tests=False) as root:
        require(base == read(root, CASE), "base differs")
        setup = elapsed(start)
        result = collect(base, inputs, root, work)
    result.update(roster=records, setup=setup, total=elapsed(start))
    store(dest, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    trial(parser.parse_args().work)
