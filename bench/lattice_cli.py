"""Replay a reviewed pair of archived failed implementations with the installed CLI."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from mosaic.ledger import Ledger
from mosaic.workspace import git

from .collective import DATA_ID, PATH, base, unit
from .collective_data import inventory
from .collective_runtime import clock, spent
from .evidence import read, require, sha
from .study import atomic
from .verify_lattice import ARCHIVES, load

# The reviewed originals have one arithmetic function with integer inputs.
# Never run an area of the corpus outside the isolated guest by default.
ORIGINALS = [
    "c64819dff7d07842366fdcc284dc7002fe613b868ff690b3c22feb680fa93378",
    "48948045158e7382950019ed6588807ebc09e21c483dfcba8f85a1e9878a287b",
]
THIRD = "dbe92c14008d4a19e76692d299c3054749f5fc50411305909b5c42515e356583"
CHECK = """import unittest
from unit import eat

class Examples(unittest.TestCase):
"""
EXTRA = """from itertools import product
from unit import eat
count=0
for args in later:
    number, need, remaining=args
    value=eat(*args)
    expected=[number+need,remaining-need] if need<=remaining else [number+remaining,0]
    assert type(value)==list and all(type(v)==int for v in value) and value==expected
    count+=1
for start, requested, available in product(range(64),repeat=3):
    taken=min(available,requested)
    value=eat(start,requested,available)
    assert type(value)==list and all(type(v)==int for v in value)
    assert value==[start+taken,available-taken]
print(count,64**3)
"""


def inputs():
    cases, _, _ = inventory()
    require(sha(cases) == DATA_ID, "archive identity")
    case = next(c for c in cases if c["n"] == 159)
    record = next(r for r in load(ARCHIVES[1])["cases"] if r["id"] == 159)
    items = {sha(unit(text)): unit(text) for text in case["variants"]}
    keys = [record["keys"][i] for i in record["pools"][69]]
    require(
        keys == ORIGINALS and record["keys"][426] == THIRD, "review the three program identities"
    )
    require(sha(base(case)) == record["keys"][record["base"]], "base")
    tests = CHECK
    for i, args in enumerate(case["public"]):
        n, d, r = args
        result = [n + min(r, d), max(0, r - d)]
        tests += (
            f"    def test_{i:02d}(self):\n        self.assertEqual(eat({n},{d},{r}), {result!r})\n"
        )
    return case, base(case), tests, [items[k] for k in keys], record


def run(root, exe, *, simplify=False):
    start = clock()
    case, initial, checks, attempts, prior = inputs()
    repo = root / "repo"
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / "tests").mkdir()
    (repo / "tests/test_examples.py").write_text(checks)
    (repo / PATH).write_text(initial[PATH])
    git(repo, "add", "tests", PATH)
    git(
        repo,
        "-c",
        "user.name=Local",
        "-c",
        "user.email=local@localhost",
        "commit",
        "-qm",
        "examples",
    )
    patches = []
    for i, t in enumerate(attempts):
        path = root / f"input-{i}.patch"
        (repo / PATH).write_text(t[PATH])
        path.write_bytes(git(repo, "diff", "--", PATH))
        patches.append(str(path))
    (repo / PATH).write_text(initial[PATH])
    require(not git(repo, "status", "--porcelain"), "unexpected changes")
    costs = {"preparation": spent(start)}

    def invoke(label, args, expect):
        begin = clock()
        p = subprocess.run(
            [exe, "--state", str(root / "state"), *args],
            cwd=repo,
            capture_output=True,
            timeout=5400,
            check=False,
        )
        costs[label] = spent(begin)
        require(p.returncode in expect, (p.stderr or p.stdout).decode(errors="replace")[-950:])
        r = json.loads(p.stdout)
        atomic(root / (label + ".json"), r)
        require(not git(repo, "status", "--porcelain"), "modified working files")
        return r

    rescue = invoke(
        "rescue",
        ["rescue", *patches, "--source-errors", "--timeout", "300", "--budget", "8", "--json"],
        [0, 1],
    )
    report = read(Path(rescue["report"]))
    require(
        rescue["audited"]
        and rescue["checks"] == 18
        and report["cost"]["recovery_model_calls"] == 0,
        "rescue",
    )
    for index in prior["pools"][69]:
        traced = next(r for r in report["trace"] if r["tree"] == prior["keys"][index])
        require(traced["passed"] == prior["values"][index][0], "archived result")
    summary = {
        "base": report["trace"][0]["tree"],
        "outcome": rescue["status"],
        "cost": costs,
        "rescue_processes": rescue["test_processes"],
        "trace": [[r["role"], r["tree"], r["passed"]] for r in report["trace"]],
    }
    print(
        "first", summary["outcome"], [(t[0], t[1][:7], t[2]) for t in summary["trace"]], flush=True
    )
    require("next" in rescue and rescue["status"] == "exhausted", "changed first search")
    options = ["--simplify", "nonnegative"] if simplify else []
    result = invoke("combine", ["combine", "unit.py:eat", "--json", *options], [0, 1])
    if simplify:
        proof = result["trials"][-1]["equivalence"]
        require(
            proof["systems"] > 0 and proof["domain"] == "nonnegative",
            "missing agreement certificate",
        )
    audit = invoke("audit", ["audit", result["receipt"]], [0])
    require(audit["decision_replay"] and audit["consistent"], "failed combination audit")
    summary.update(audit=audit, programs=result["programs"], excluded=result["excluded"])
    print("combine", result["status"], result.get("minimum_workers"), flush=True)
    summary.update(
        status=result["status"],
        examples=result["example_count"],
        cost_combine=result["cost"],
        trials=result.get("trials", []),
    )
    require(result.get("patch"), "failed reconstruction")
    patch = Path(result["patch"])
    require(result["from_tests"] and result["example_count"] == 18, "wrong sample")
    require(sha(patch.read_bytes()) == result["patch_sha256"], "patch")
    require(result["minimum_workers"] == 3, "changed minimum")
    with Ledger(root / "state") as ledger:
        tree = ledger.ws.apply(patch.read_bytes())
        require(sha(tree) == result["trials"][-1]["tree"], "application mismatch")
    summary["solution"] = sha(tree)
    seen = set().union(*result["trials"][-1]["terms"])
    require(seen == {*ORIGINALS, THIRD}, "contributors")
    t = clock()
    git(repo, "apply", "--check", str(patch))
    git(repo, "apply", str(patch))
    require((repo / PATH).read_text() == tree[PATH], "wrong source")
    for _ in range(2):
        answer = subprocess.run(
            [sys.executable, "-B", "-c", f"later={case['gate']!r}\n" + EXTRA],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
            timeout=600,
        )
        require(answer.stdout.strip() == "128 262144", "independent checks")
    costs["verification"] = spent(t)
    summary.update(reserved=128, grid=262144, repeats=2)
    summary["total"] = spent(start)
    atomic(root / "summary.json", summary)
    print(summary["total"], summary.get("reserved"), summary.get("grid"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument(
        "--simplify",
        action="store_true",
        help="also require a proof for nonnegative integer arguments",
    )
    ns = p.parse_args()
    executable = shutil.which("mosaic")
    require(executable and not ns.folder.exists(), "install Mosaic and choose a new directory")
    run(ns.folder.resolve(), executable, simplify=ns.simplify)
