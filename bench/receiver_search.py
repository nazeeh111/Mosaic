"""Compare identical-input planners. A public trace never has access to the grade."""

from __future__ import annotations

import argparse
import subprocess
from collections import Counter
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve

from .evidence import read, require, sha
from .receiver_pool import FOLDER, TASKS, interpreter, load, observe, pin
from .relation_study import spent, timer
from .study import atomic, patch

METHODS = (
    "select",
    "whole",
    "adaptive",
    "paired",
    "frozen",
    "greedy",
    "consensus",
    "additive",
    "evolve",
    "random",
    "propagate",
    "compose",
)
BUDGET = 8
SEED = 378


def study(case):
    folder = FOLDER / case
    info, base, inputs = load(case)
    initial = {sha(base): base, **inputs}
    with interpreter(case) as py:
        version = subprocess.check_output(
            [py, "-IB", "-c", "import sys;print(sys.version.split()[0])"], text=True
        ).strip()
    require(version == info["python"], "different interpreter")
    require(
        all((folder / "public" / (key + ".json")).is_file() for key in initial),
        "run receiver_pool measure first",
    )
    names = sorted(observe(case, base, base)["checks"])
    target = (1 << len(names)) - 1
    decisions = folder / "decisions"
    decisions.mkdir(exist_ok=True)
    pin(
        decisions / "pin.json",
        {
            "pool": sha(info),
            "names": names,
            "seed": SEED,
            "budget": BUDGET,
            "methods": list(METHODS),
            "driver": sha(Path(__file__).read_bytes()),
        },
    )

    def compare(label):
        wait = Counter()
        trace = []

        def visit(tree, role):
            before = timer()
            key = sha(tree)
            require(key not in trace, "charged the same program twice")
            if key not in initial:
                pin(folder / "trees" / (key + ".json"), tree)
            receipt = observe(case, base, tree)
            checks = receipt.get("checks")
            if checks is None:
                outcome = None
            else:
                require(sorted(checks) == names, "changed check names")
                outcome = sum(1 << j for j, n in enumerate(names) if checks[n])
            trace.append(key)
            wait.update(spent(before))
            return {"passed": outcome}

        start = timer()
        space = Space(
            base, list(inputs.values()), propagate=label == "propagate", compose=label == "compose"
        )
        method = "adaptive" if label in ("select", "propagate", "compose") else label
        result = solve(
            space, names, visit, method=method, budget=0 if label == "select" else BUDGET, seed=SEED
        )
        winner = None if result["winner"] is None else sha(space.render(result["winner"]))
        require(
            trace[: len(initial)] == list(initial)
            and len(trace) == len(initial) + result["attempts"],
            "trace length",
        )
        require(
            winner is None
            or any(r["tree"] == winner and r["passed"] == target for r in result["trace"]),
            "invalid success",
        )
        verdict = {
            "status": result["status"],
            "trace": trace,
            "winner": winner,
            "attempts": result["attempts"],
        }
        charge = spent(start)
        return {**verdict, "planning": {k: charge[k] - wait[k] for k in charge}}

    for method in METHODS:
        file = decisions / (method + ".json")
        if not file.exists():
            result = compare(method)
            atomic(file, result)
        row = read(file)
        for key in row["trace"]:
            version = read(folder / "trees" / (key + ".json"))
            probe = read(folder / "public" / (key + ".json"))
            require(
                sha(version) == key == probe["tree"]
                and sha(patch(base, version)) == probe["patch"],
                "changed observation",
            )
        print(
            case,
            method,
            row["status"],
            row["attempts"],
            (row["winner"] or "")[:10],
            round(row["planning"]["seconds"], 2),
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=TASKS)
    study(parser.parse_args().case)
