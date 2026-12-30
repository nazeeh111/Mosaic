"""Check three development nominations with separate specifications, after selection only."""

from __future__ import annotations

import argparse
import itertools
from pathlib import Path

from .collective import unit
from .collective_data import inventory
from .collective_runtime import build, clock, spent
from .evidence import require, sha
from .loop_repair import DATA_ID, PUBLIC, pools, run
from .verify_fresh import read_gz, write

# These answer programs are post-selection diagnostics. No source or
# observation from them enters the search or the original archive.
ANSWERS = {
    96: "return [k for k in range(2,x) if all(k % d for d in range(2,k))]",
    109: "return not x or any(x[k:]+x[:k] == sorted(x) for k in range(len(x)))",
    130: "return [1 if k == 0 else 3 if k == 1 else 1 + k/2 if k%2 == 0 else float((k//2+1)*(k//2+3)) for k in range(x+1)]",
}


def extra(case):
    n = case["n"]
    used = {sha(x) for x in case["public"] + case["gate"]}
    if n == 109:
        tests = ([list(xs)] for k in range(7) for xs in itertools.permutations(range(-3, k - 3)))
    else:
        tests = ([i] for i in range(int(n == 96), 129))
    return [x for x in tests if sha(x) not in used]


def floats(src, entry):
    # Only for the numeric sequence diagnostic. Require a list of
    # exactly representable small integers or finite floats in range.
    prefix = src.replace(f"def {entry}(", "def raw(", 1)
    return (
        prefix
        + f"""
def {entry}(n):
    values = raw(n)
    if isinstance(values,list) and all(isinstance(v,(int,float)) and abs(v)<9007199254740992 for v in values):
        return [float(v) for v in values]
    return None
"""
    )


def check(case, record, public, runtime):
    n = case["n"]
    known = public["rows"][str(n)]

    def lookup(src):
        return known["values"][sha(unit(src))]["answer"]

    plans, programs = run(case, record, lookup)
    require(set(programs) == known["values"].keys(), "new generated programs")
    for arm, rec in plans["plans"].items():
        require(
            all(rec[k] == known["plans"][arm][k] for k in ("winner", "proposals")), "changed plan"
        )
    programs.update({sha(unit(s)): s for s in case["variants"]})
    fixed = case["public"] + case["gate"]
    tests = extra(case)
    expected = f"def {case['fn']}(x):\n    {ANSWERS[n]}\n"
    values = {}
    for label, inputs, answer in (
        ("archive", fixed, case["reference"]),
        ("extra", tests, expected),
    ):
        rounds = []
        for i in range(2):
            with runtime.session("collective_judge.py") as (setup, submit):
                setup({**case, "public": inputs, "reference": answer})
                if label == "extra":
                    require(
                        submit(case["reference"]) == (1 << len(inputs)) - 1,
                        "independent specification disagrees",
                    )
                rounds.append({k: submit(programs[k]) for k in sorted(programs, reverse=bool(i))})
        require(rounds[0] == rounds[1], "inconsistent recheck")
        values[label] = {"n": len(inputs), "inputs": sha(inputs), "results": rounds}
    if n == 130:
        with runtime.session("collective_judge.py") as (setup, submit):
            setup({**case, "public": fixed, "reference": floats(case["reference"], case["fn"])})
            values["numeric"] = {k: submit(floats(src, case["fn"])) for k, src in programs.items()}
    return values


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--public", type=Path, default=PUBLIC)
    a = p.parse_args()
    require(not a.dest.exists(), "record already exists")
    start = clock()
    cases, _, blob = inventory()
    require(sha(cases) == DATA_ID, "roster changed")
    raw = read_gz(a.public)
    rows = {}
    with build(blob) as runtime:
        require(
            runtime.version == raw["pin"]["runtime"] and runtime.identity == raw["pin"]["stdlib"],
            "different guest",
        )
        setup = spent(start)
        for r in pools():
            n = r["id"]
            if n not in ANSWERS:
                continue
            before = clock()
            case = next(c for c in cases if c["n"] == n)
            obs = check(case, r, raw, runtime)
            rows[str(n)] = {**obs, "time": spent(before)}
            full = (1 << obs["extra"]["n"]) - 1
            print(
                n,
                obs["extra"]["n"],
                sum(y == full for y in obs["extra"]["results"][0].values()),
                rows[str(n)]["time"],
                flush=True,
            )
    data = {
        "public": sha(raw),
        "rows": rows,
        "total": spent(start),
        "setup": setup,
        "files": {
            p: sha(Path(__file__).with_name(p).read_bytes())
            for p in ("loop_checks.py", "collective_judge.py")
        },
    }
    write(a.dest, data)
    print(sha(data), data["total"])


if __name__ == "__main__":
    main()
