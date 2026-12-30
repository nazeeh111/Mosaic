"""Run a previously measured nine-library pool through Git and the public rescue command."""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
import textwrap
from pathlib import Path
from unittest.mock import patch

from mosaic.ledger import Ledger
from mosaic.rescue import prepare
from mosaic.workspace import git, resolve

from .evidence import read, require, sha
from .learned_order_inputs import PINS, Transfer
from .relation_study import spent, timer
from .separation import generate
from .sources import DATA
from .study import atomic
from .verify_locating import PUBLIC, read_gz

SEED = 384011
BRANCHES = [f"worker-{i}" for i in range(4)]
TEST = """import math, re, unittest, warnings
from collections.abc import Iterable, Iterator
from math import floor
from pathlib import Path
from typing import Optional
from unicodedata import bidirectional
_IS_UCS2 = False
_SURROGATE_MIN, _SURROGATE_MAX = 55296, 56319

def check(i, limit=48):
    path, entry, cases = examples[i]
    scope = globals().copy()
    try:
        exec(compile(Path(path).read_text(), path, 'exec'), scope)
        for args, expected in cases[:limit]:
            value = scope[entry](*args)
            if isinstance(value, Iterator):
                value = tuple(value)
            if ('value', value) != expected:
                return False
    except (ArithmeticError, TypeError, IndexError, ValueError, KeyError, AttributeError, SyntaxError):
        return False
    return True
"""


def fixture(order, modules, ks):
    # The reader has already checked this pin. Keep the helper code local.
    raw = (DATA / "learned_order/jellyfish.txt").read_bytes()
    require(sha(raw) == PINS["jellyfish"]["sha256"], "helper source")
    text = raw.decode()
    (node,) = (
        n
        for n in ast.walk(ast.parse(text))
        if isinstance(n, ast.FunctionDef) and n.name == "_check_type"
    )
    suite = TEST + textwrap.dedent(ast.get_source_segment(text, node))
    pattern = ks["xlsxwriter"].env["re_range_parts"].pattern
    suite += f"\nre_range_parts = re.compile({pattern!r})\n"
    examples = [(p, k.fn, k.public) for p, k in zip(order, modules, strict=True)]
    require(ast.literal_eval(repr(examples)) == examples, "test data not literal")
    suite += f"examples = {examples!r}\n\nclass Contract(unittest.TestCase):\n"
    for i in range(len(order)):
        suite += f"    def test_{i}(self): self.assertTrue(check({i}))\n"
    return suite + "    def test_9(self): self.assertTrue(all(check(i, 1) for i in range(9)))\n"


def history(repo, initial, trace):
    """Each step is a real commit, including empty commits and complete reversions."""
    git(repo, "init", "-q", "-b", "scratch")
    commands = bytearray()
    tips = {}

    def line(value):
        commands.extend(value.encode() + b"\n")

    def data(value):
        raw = value.encode()
        line(f"data {len(raw)}")
        commands.extend(raw + b"\n")

    def commit(branch, mark, tree, old):
        line(f"commit refs/heads/{branch}")
        line(f"mark :{mark}")
        line(f"committer Worker <worker@example.org> {1700000000 + mark} +0000")
        data(f"step {mark}")
        if mark > 1:
            line(f"from :{tips.get(branch, 1)}")
        for path, source in sorted(tree.items()):
            if old.get(path) != source:
                line(f"M 100644 inline {path}")
                data(source)
        line("")
        tips[branch] = mark

    commit("base", 1, initial, {})
    previous = {}
    for i, (agent, tree) in enumerate(trace, 2):
        commit(BRANCHES[agent], i, tree, previous.get(agent, initial))
        previous[agent] = tree
    line("done")
    git(repo, "fast-import", "--quiet", data=bytes(commands))
    git(repo, "switch", "-q", "base")


def create(root, row):
    start = timer()
    ks = {n: Transfer(n) for n in PINS}
    base, order, modules, trace = generate(ks, SEED, 2)
    require(sha([(i, sha(t)) for i, t in trace]) == row["visits"], "changed worker steps")
    require(
        list(dict.fromkeys([sha(base), *(sha(t) for _, t in trace)])) == row["inputs"],
        "changed histories",
    )
    tests = fixture(order, modules, ks)
    repo = root / "repo"
    repo.mkdir(parents=True)
    history(repo, {**base, "tests/test_contract.py": tests}, trace)
    pin = {
        "seed": SEED,
        "base": resolve(repo, "base"),
        "tips": [resolve(repo, b) for b in BRANCHES],
        "input": sha(row),
        "tests": sha(tests.encode()),
        "steps": len(trace),
        "generation": spent(start),
    }
    atomic(root / "fixture.json", pin)
    return pin


def collect(repo, base, row):
    run = subprocess.run
    calls = 0

    def count(*args, **kw):
        nonlocal calls
        if args[0][0] == "git":
            calls += 1
        return run(*args, **kw)

    start = timer()
    with patch.object(subprocess, "run", count):
        paths, snaps = prepare(repo, base, [], BRANCHES, "tests", None)
    bill = spent(start)
    visits = [(i // 54, sha(t)) for i, (_, _, t, _) in enumerate(snaps)]
    require(paths == sorted(row["order"]) and sha(visits) == row["visits"], "import drift")
    return {
        "count": len(snaps),
        "calls": calls,
        "visits": sha(visits),
        "receipt": sha(snaps),
        "cost": bill,
    }


def live(root, row, budget):
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "mosaic",
        "--state",
        str(root / "state"),
        "rescue",
        "--repo",
        str(root / "repo"),
        "--base",
        "base",
        "--timeout",
        "120",
        "--budget",
        str(budget),
        "--json",
    ]
    for branch in BRANCHES:
        cmd.extend(["--branch", branch])
    start = timer()
    p = subprocess.run(cmd, capture_output=True, check=False)
    bill = spent(start)
    if p.returncode not in (0, 1):
        raise ValueError(p.stderr.decode(errors="replace")[-800:])
    info = json.loads(p.stdout)
    report = read(Path(info["report"]))
    observed = [(r["tree"], r["passed"]) for r in report["trace"]]
    for h, answer in observed:
        if h in row["programs"]:
            require(row["programs"][h]["score"] == answer, "different outcome")
    initial = [h for h, _ in observed[: len(row["inputs"])]]
    require(initial == row["inputs"] and info["audited"], "different committed history")
    search = [h for h, _ in observed[len(initial) :]]
    result = {
        "cost": bill,
        "trace": observed,
        "prior_search": search == row["arms"]["automatic"]["trials"][: len(search)],
        "receipt": {
            k: info[k]
            for k in (
                "status",
                "checks",
                "snapshots",
                "added",
                "attempts",
                "cost",
                "seconds",
                "discovery_seconds",
            )
        },
    }
    if "patch" in info:
        raw = Path(info["patch"]).read_bytes()
        with Ledger(root / "state") as log:
            tree = log.ws.apply(raw)
        require(
            sha(tree) == row["arms"]["automatic"]["winner"] == report["tree"], "different solution"
        )
        result.update(patch=sha(raw), confirmed=len(report["confirmations"]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("create", "collect", "live"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--budget", type=int, default=24)
    a = parser.parse_args()
    row = read_gz(PUBLIC)["rows"][f"fresh-{SEED}"]
    root = a.directory.resolve()
    if a.stage == "create":
        print(create(root, row))
        return
    dest = a.record or root / (a.stage + ".json")
    require(not dest.exists(), "record already exists")
    pin = read(root / "fixture.json")
    repo = root / "repo"
    require(
        pin["input"] == sha(row)
        and pin["base"] == resolve(repo, "base")
        and [resolve(repo, b) for b in BRANCHES] == pin["tips"],
        "different Git fixture",
    )
    data = collect(repo, pin["base"], row) if a.stage == "collect" else live(root, row, a.budget)
    atomic(dest, data)
    print({k: v for k, v in data.items() if k != "trace"})


if __name__ == "__main__":
    main()
