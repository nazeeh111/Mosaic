"""Sequential comparison over the pinned, controlled repair workers."""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.experience import preferences, receipt, signatures
from mosaic.workspace import canonical, digest

from .controlled import elapsed, timer
from .kernels import DEVELOPMENT, FRESH, TRANSFER, Kernel, walk
from .sources import DATA

METHODS = (
    "select",
    "whole",
    "consensus",
    "additive",
    "greedy",
    "evolve",
    "paired",
    "adaptive",
    "majority",
    "experience",
)
NAMES = list(map(str, range(48)))
TARGET = (1 << 48) - 1
PRIVATE = (1 << 64) - 1
PATH = "unit.py"
SEEDS = range(20100, 20124)


def majority(space, sources):
    # With the same line identity, simply count which version appeared
    # more often in *base* source. Ignore all test outcomes and proposals.
    counts = collections.Counter()
    for text in sources:
        counts.update(set(text.split("\n")))
    out = {}
    source = space.base[PATH]
    for b, *_ in signatures(space):
        e = space.items[b]
        i = source.rfind("\n", 0, e.start) + 1
        j = source.find("\n", e.end)
        if j == -1:
            j = len(source)
        left = counts[source[i:j]]
        right = counts[source[i : e.start] + e.text + source[e.end : j]]
        if left != right:
            out[b] = [right, left]
    return out


def episode(k, seed, history):
    start = timer()
    base = k.broken(seed)
    agents = [walk(base, k.sites, i, seed, k.measure) for i in range(4)]
    inputs = list(dict.fromkeys(t for run in agents for t in run))
    pool = [{PATH: t} for t in inputs]
    source = {PATH: base}
    task = digest([k.name, base])
    key = digest(source)
    generation = elapsed(start)
    decisions = {}
    answers = {}
    histories = {oid: data for oid, data in history.items() if oid != key}

    def measure(tree, role):
        return {"passed": k.measure(tree[PATH])}

    # Rotate method order to distribute contention. No method receives
    # the results of any other method, including acceptance.
    shift = seed % len(METHODS)
    for name in METHODS[shift:] + METHODS[:shift]:
        start = timer()
        space = Space(source, pool)
        advice = {}
        algorithm = name
        if name == "experience":
            algorithm = "adaptive"
            if histories:
                advice = preferences(space, [pair[0] for pair in histories.values()], task)
        elif name == "majority":
            algorithm = "adaptive"
            advice = majority(space, [pair[1] for pair in histories.values()])
        elif name == "select":
            algorithm = "adaptive"
        plan = solve(
            space,
            NAMES,
            measure,
            method=algorithm,
            seed=seed,
            budget=0 if name == "select" else 8,
            preferences=advice,
        )
        answer = plan["winner"]
        if answer is not None:
            answers[name] = space.render(answer)[PATH]
        trace = plan["trace"]
        if name == "select":
            learning_trace = trace
            original = space.originals
        decisions[name] = {
            "status": plan["status"],
            "first": plan["first_hit"],
            "answer": answer,
            "hash": digest(answers[name]) if name in answers else None,
            "trace": [[r["mask"], r["passed"]] for r in trace],
            "matches": len(advice),
            "guided": sum(r["decision"].get("arm") == "experience" for r in trace),
            "search": elapsed(start),
        }
    training = None
    teach = timer()
    if key not in history and not any(t["passed"] == TARGET for t in learning_trace):
        training = receipt(space, learning_trace, task, digest(learning_trace))
        history[key] = (training, base)
    learning = elapsed(teach)

    def grade(text):
        return k.measure(text) == TARGET and k.measure(text, True) == PRIVATE

    # Only this section has access to the private outcomes. Evaluate
    # every distinct original, including any that fail the public tests.
    start = timer()
    if k.measure(base) == TARGET or not grade(k.text):
        raise ValueError("bad controls")
    passing = [digest(t) for t in inputs if grade(t)]
    controls = elapsed(start)
    for name, decision in decisions.items():
        start = timer()
        proposed = answers.get(name)
        decision["passed"] = proposed is not None and grade(proposed)
        decision["exact"] = proposed == k.text
        decision["gate"] = elapsed(start)
        decision["novel"] = (
            decision["passed"] and not passing and proposed not in inputs and proposed != base
        )
    return {
        "kernel": k.name,
        "seed": seed,
        "task": task,
        "source": key,
        "generation": generation,
        "learning": learning,
        "controls": controls,
        "workers": 4,
        "actions": sum(map(len, agents)),
        "inputs": len(inputs),
        "passing": passing,
        "prior": list(histories),
        "added": training,
        "decisions": decisions,
        "original": original,
        "model_calls": 0,
        "inference_usd": 0,
    }


def study(folder, dev=False):
    folder.mkdir(parents=True, exist_ok=True)
    here = Path(__file__).resolve().parent
    files = [
        Path(__file__),
        here / "kernels.py",
        here / "controlled.py",
        here / "kernels.json",
        *sorted((here.parent / "mosaic").glob("*.py")),
    ]
    identity = digest({f.name: digest(f.read_bytes()) for f in files})
    for name in DEVELOPMENT if dev else TRANSFER + FRESH:
        path = folder / (name + ".jsonl")
        start = timer()
        k = Kernel(name)
        setup = elapsed(start)
        history = {}
        done = []
        if path.exists():
            for line in path.read_text().splitlines():
                row = json.loads(line)
                seed = SEEDS[len(done)]
                source = k.broken(seed)
                if (
                    row["identity"] != identity
                    or row["kernel"] != name
                    or row["seed"] != seed
                    or row["source"] != digest({PATH: source})
                    or row["record"] != digest({a: b for a, b in row.items() if a != "record"})
                ):
                    raise ValueError("changed experiment or mismatched resume point")
                if row["added"]:
                    history[row["source"]] = (row["added"], source)
                done.append(row)
        with path.open("a") as f:
            for seed in SEEDS[len(done) :]:
                data = episode(k, seed, history)
                data.update(identity=identity, setup=setup if not done else None)
                print(canonical({**data, "record": digest(data)}), file=f, flush=True)
                done.append(data)
        print(
            name,
            "failed",
            sum(not d["passing"] for d in done),
            {m: sum(d["decisions"][m]["novel"] for d in done) for m in METHODS},
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DATA / "experience")
    p.add_argument("--dev", action="store_true")
    args = p.parse_args()
    study(args.out, args.dev)
