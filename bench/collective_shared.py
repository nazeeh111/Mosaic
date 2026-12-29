"""Share exact program measurements across independently planned archive experiments."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from .collective import METHODS, PATH, episode, load_panel, read, unit, write
from .collective_pack import compact
from .collective_runtime import build, clock, spent
from .evidence import require, sha
from .verify_collective import accounting, verify


class Measurements:
    """Cache the first execution of a program within one task. Drop it at the task boundary."""

    def __init__(self, execute):
        self.execute = execute
        self.result = {}
        self.requests = 0

    def __call__(self, text):
        self.requests += 1
        if text not in self.result:
            self.result[text] = self.execute(text)
        return self.result[text]

    def confirm(self, texts, other):
        rechecks = {}
        for text in sorted(texts):
            fresh = other(text)
            require(sha(fresh) == sha(self.result[text]), "changed witness or proposal")
            rechecks[sha(unit(text))] = fresh
        return {
            "requested": self.requests,
            "evaluated": len(self.result),
            "confirmed": len(texts),
            "rechecks": sha(rechecks),
        }


def untimed(row):
    # Bind all selected program identities and observed failures, excluding
    # clocks, which cannot be identical on the second execution.
    plans = {
        m: [plan[:-1] if isinstance(plan, list) else plan for plan in group]
        for m, group in row["plans"].items()
    }
    return sha({**row, "plans": plans})


def shared(case, execute, repeat):
    cache = Measurements(execute)
    witnesses = set()
    results = {}
    spaces = {}
    for method in METHODS:
        raw, programs = episode(case, method, cache, spaces=spaces)
        results[method] = raw
        witnesses.update(
            programs[d["selected"]][PATH] for d in raw["decisions"].values() if "selected" in d
        )
    row = compact(results)
    return {"id": case["n"], "replay": untimed(row), **cache.confirm(witnesses, repeat)}


def check(public, records):
    """Count logical calls and physical executions from the disjoint baseline."""
    verify(public)
    require(records["public"] == sha(public), "mismatched run")
    accounting(records["total"], [records["setup"], records["run"]])
    require(all(v > 0 for v in records["run"].values()), "empty run clock")
    counts = Counter()
    for row, item in zip(public["cases"], records["cases"], strict=True):
        require(
            type(item["id"]) is int and row["id"] == item["id"] and untimed(row) == item["replay"],
            "different policy result",
        )
        inputs = {row["base"], *[i for i, _ in row["inputs"]]}
        queries = len(inputs) * len(METHODS)
        selections = set()
        for plans in row["plans"].values():
            for plan in plans:
                if isinstance(plan, list):
                    queries += len(plan[0]) + 1
                    selections.add(plan[1])
        expected = {
            "requested": queries,
            "evaluated": len(row["keys"]),
            "confirmed": len(selections),
        }
        require(sha({k: item[k] for k in expected}) == sha(expected), "shared query accounting")
        marks = {row["keys"][i]: row["values"][i] for i in selections}
        require(sha(marks) == item["rechecks"], "wrong witness recheck")
        counts.update(expected)
    return dict(counts)


def run(path):
    begin = clock()
    public = read(path)
    verify(public)
    phase = public["panel"]["phase"]
    cases, _, blob = load_panel(phase)
    # Do not give any earlier decision or measured result to either guest.
    result = {"public": sha(public), "cases": []}
    with build(blob) as runtime:
        require(runtime.version == public["panel"]["runtime"], "different runtime")
        result["setup"] = spent(begin)
        test = clock()
        with runtime.session() as (setup, submit), runtime.session() as (setup_other, repeat):
            for case in cases:
                setup(case)
                setup_other(case)
                row = shared(case, submit, repeat)
                result["cases"].append(row)
                print(row["id"], row["requested"], row["evaluated"], row["confirmed"], flush=True)
        result["run"] = spent(test)
    result["total"] = spent(begin)
    print(check(public, result), result["total"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--verify", action="store_true", help="check a recorded run without executing any programs"
    )
    args = parser.parse_args()
    if args.verify:
        print(check(read(args.public), read(args.output)))
    else:
        require(not args.output.exists(), "choose a new output path")
        write(args.output, run(args.public))
