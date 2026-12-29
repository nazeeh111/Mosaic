"""Train only on previous workers' public failures and seal transfer decisions before grading."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.workspace import canonical, digest

from .controlled import elapsed, timer
from .distance_study import PANEL, generate, method_trial, observed
from .evidence import require
from .experience import NAMES, PATH, TARGET
from .kernels import DEVELOPMENT, Kernel
from .learned_order import fit, keys, offsets, propose
from .learned_order_inputs import PINS, Transfer

TEACHERS = DEVELOPMENT + PANEL
TRAIN = range(51800, 51824)
TEST = range(92800, 92824)
STANDARD = (
    "select",
    "whole",
    "consensus",
    "greedy",
    "random",
    "evolve",
    "additive",
    "paired",
    "frozen",
    "adaptive",
    "distance",
)
PRIORS = ("frequency", "best", "votes")
METHODS = STANDARD + ("ordinal", "current", "boolean", "boolean-votes", *PRIORS)


def seal(value):
    return {**value, "digest": digest(value)}


def save(path, value):
    data = gzip.compress(canonical(seal(value)).encode(), mtime=0)
    with path.open("xb") as stream:
        stream.write(data)


def identity():
    here = Path(__file__).parent
    files = [
        here / p
        for p in (
            "learned_order.py",
            "learned_order_study.py",
            "learned_order_inputs.py",
            "learned_order_inputs.json",
            "kernels.py",
            "kernels.json",
            "controlled.py",
            "distance_study.py",
            "experience.py",
        )
    ]
    files.extend(sorted((here.parent / "mosaic").glob("*.py")))
    return digest([sys.version, *[digest(p.read_bytes()) for p in files]])


def resume(path, pin):
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    for row in rows:
        record = row.pop("digest")
        require(record == digest(row) and row.pop("pin") == pin, "changed checkpoint")
    return rows


def checkpoint(path, pin, row):
    with path.open("a") as stream:
        print(canonical(seal({**row, "pin": pin})), file=stream)


def space_for(base, inputs):
    space = Space({PATH: base}, [{PATH: t} for t in inputs])
    require(not any(space.conflicts.values()), "expected independent choices")
    # The benchmark permits only a known token substitution on each line.
    original = base.splitlines(True)
    last = -1
    for bit in space.items:
        text = space.render(bit)[PATH]
        diffs = [
            j
            for j, (x, y) in enumerate(zip(original, text.splitlines(True), strict=True))
            if x != y
        ]
        require(len(diffs) == 1 and diffs[0] > last, "expected one binary choice per changed line")
        last = diffs[0]
        require(any(m & bit for m in space.originals), "extra non-worker alternative")
    return space


def train_one(k, seed):
    base, runs, inputs, _ = generate(k, seed)
    space = space_for(base, inputs)
    rows = {0: k.measure(base)}
    rows.update({m: k.measure(t) for m, t in zip(space.originals, inputs, strict=True)})
    return {
        "name": k.name,
        "seed": seed,
        "source": digest(base),
        "steps": sum(map(len, runs)),
        "keys": keys(space),
        "rows": list(rows.items()),
    }


def train(out, pin):
    path = out / "train.jsonl"
    rows = resume(path, pin)
    expected = [(n, s) for n in TEACHERS for s in TRAIN]
    require([(r["name"], r["seed"]) for r in rows] == expected[: len(rows)], "training schedule")
    previous = None
    for name, seed in expected[len(rows) :]:
        start = timer()
        if previous != name:
            k = Kernel(name)
            previous = name
        row = train_one(k, seed)
        row["time"] = elapsed(start)
        checkpoint(path, pin, row)
        rows.append(row)
        if seed == TRAIN.stop - 1:
            print("Training", name, len(rows), flush=True)
    priors = {}
    for method in PRIORS:
        start = timer()
        book = fit(rows, TARGET, method)
        priors[method] = {"book": book, "time": elapsed(start)}
    return {"rows": rows, "priors": priors}


def trial(k, base, inputs, method, book):
    start = timer()
    space = space_for(base, inputs)
    weighted = method not in ("boolean", "boolean-votes")

    def measure(tree, role):
        if weighted:
            return observed(k, tree[PATH])
        return {"passed": k.measure(tree[PATH])}

    plan = solve(space, NAMES, measure, budget=0)
    trace = plan["trace"]
    answer = plan["winner"]
    weights = offsets(keys(space), book)
    if answer is None:
        for _ in range(8):
            rows = {r["mask"]: r["passed"] for r in trace}
            distances = {r["mask"]: r["distance"] for r in trace} if weighted else None
            m = propose(rows, distances, weights, local=method == "ordinal")
            if m is None:
                break
            require(m not in rows and space.valid(m), "unsupported proposal")
            candidate = space.render(m)
            rec = measure(candidate, "search")
            trace.append({"mask": m, "role": "search", **rec})
            if rec["passed"] == TARGET:
                answer = m
                break
    return {
        "answer": answer,
        "trace": [[r["mask"], r["passed"]] for r in trace],
        "hash": digest(space.render(answer)[PATH]) if answer is not None else None,
        "search": elapsed(start),
    }, trace


def search_one(k, seed, priors):
    start = timer()
    base, runs, inputs, _ = generate(k, seed)
    space = space_for(base, inputs)
    index = dict(zip(inputs, space.originals, strict=True))
    base_passes = k.measure(base) == TARGET
    details = {
        "name": k.name,
        "seed": seed,
        "source": digest(base),
        "keys": keys(space),
        "runs": [[index[text] for text in run] for run in runs],
        "generation": elapsed(start),
    }
    if base_passes:
        return {**details, "status": "passing-base"}
    methods = {}
    hints = {}
    shift = seed % len(METHODS)
    for method in METHODS[shift:] + METHODS[:shift]:
        if method in STANDARD:
            record, _, trace = method_trial(k, seed, base, runs, inputs, method, {})
            del record["first"]
        else:
            name = "votes" if method == "boolean-votes" else method
            record, trace = trial(k, base, inputs, method, priors.get(name, {}).get("book", {}))
        methods[method] = record
        for rec in trace:
            if "distance" in rec:
                value = rec["distance"]
                require(hints.setdefault(str(rec["mask"]), value) == value, "distance disagreement")
    return {**details, "status": "searched", "methods": methods, "hints": hints}


def run(folder, train_only=False):
    folder.mkdir(parents=True, exist_ok=True)
    pin = identity()
    fitting = folder / "training.json.gz"
    require(not (folder / "public.json.gz").exists(), "a complete transfer already exists")
    if not fitting.exists():
        save(fitting, {"pin": pin, **train(folder, pin)})
    prior = json.loads(gzip.decompress(fitting.read_bytes()))
    key = prior.pop("digest")
    require(key == digest(prior) and prior["pin"] == pin, "changed historical training")
    if train_only:
        return
    path = folder / "search.jsonl"
    records = resume(path, key)
    expected = list(PINS)
    require([r["name"] for r in records] == expected[: len(records)], "transfer schedule")
    for name in expected[len(records) :]:
        start = timer()
        k = Transfer(name)
        setup = elapsed(start)
        journal = folder / f"{name}.jsonl"
        jobs = resume(journal, key)
        seeds = list(TEST) if len(k.sites) >= 4 else []
        require(
            [(r["name"], r["seed"]) for r in jobs] == [(name, seed) for seed in seeds[: len(jobs)]],
            "trial schedule",
        )
        for seed in seeds[len(jobs) :]:
            item = search_one(k, seed, prior["priors"])
            checkpoint(journal, key, item)
            jobs.append(item)
        row = {"name": name, "sites": len(k.sites), "jobs": jobs, "setup": setup}
        checkpoint(path, key, row)
        records.append(row)
        print("Public", name, len(jobs), flush=True)
    require(identity() == pin, "code changed during search")
    save(
        folder / "public.json.gz",
        {"training": prior, "cases": records, "inference_usd": 0, "model_calls": 0},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--train-only", action="store_true")
    args = parser.parse_args()
    run(args.folder, args.train_only)
