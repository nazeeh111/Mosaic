"""Replay the same reviewed arithmetic pair with a nonliteral unittest contract."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from mosaic.workspace import git

from .collective import PATH, unit
from .collective_runtime import clock, spent
from .evidence import read, require, sha
from .lattice_cli import EXTRA, ORIGINALS, THIRD, inputs
from .study import atomic

CHECK = """import unittest
from unit import eat


class Portions(unittest.TestCase):
    def check_portion(self, start, request, available):
        answer = eat(start, request, available)
        self.assertIs(type(answer), list)
        self.assertEqual(len(answer), 2)
        total, leftover = answer
        self.assertIs(type(total), int)
        self.assertIs(type(leftover), int)
        self.assertEqual(total + leftover, start + available)
        self.assertGreaterEqual(total, start)
        self.assertLessEqual(total, start + request)
        self.assertGreaterEqual(leftover, 0)
        self.assertTrue(leftover == 0 or total == start + request)
"""


def run(root, *, certify=False):
    start = clock()
    exe = shutil.which("mosaic")
    require(exe and not root.exists(), "install Mosaic and choose a new directory")
    case, initial, _, attempts, prior = inputs()
    repo = root / "project"
    (repo / "tests").mkdir(parents=True)
    tests = CHECK
    for i, args in enumerate(case["public"]):
        tests += f"\n    def test_{i:02d}(self):\n        self.check_portion(*{args!r})\n"
    (repo / "tests/test_portion.py").write_text(tests)
    file = repo / PATH
    file.write_text(initial[PATH])
    git(repo, "init", "-q")
    git(repo, "add", "tests", PATH)
    git(
        repo,
        "-c",
        "user.name=Example",
        "-c",
        "user.email=example@localhost",
        "commit",
        "-qm",
        "portions",
    )
    patches = []
    for j, tree in enumerate(attempts):
        patch = root / f"attempt-{j}.patch"
        file.write_text(tree[PATH])
        patch.write_bytes(git(repo, "diff", "--", PATH))
        patches.append(str(patch))
    file.write_text(initial[PATH])
    cost = {"setup": spent(start)}

    def invoke(label, *args):
        t = clock()
        result = subprocess.run(
            [exe, "--state", str(root / "state"), *args],
            cwd=repo,
            timeout=1800,
            capture_output=True,
            check=False,
        )
        cost[label] = spent(t)
        require(
            result.returncode == 0, (result.stderr or result.stdout)[-720:].decode(errors="replace")
        )
        require(not git(repo, "status", "--porcelain"), "modified working files")
        data = json.loads(result.stdout)
        atomic(root / (label + ".json"), data)
        return data

    r = invoke(
        "rescue",
        "rescue",
        *patches,
        "--source-errors",
        "--by-call",
        "--timeout",
        "300",
        "--budget",
        "8",
        "--json",
    )
    require(r["audited"] and r["search_status"] == "exhausted" and r["checks"] == 18, "first stage")
    parent = read(Path(r["search_report"]))
    ids = [prior["base"], 386, 144, 166, 426]
    require(
        [t["tree"] for t in parent["trace"]] == [prior["keys"][i] for i in ids],
        "different worker history",
    )
    require(
        [t["passed"] for t in parent["trace"]] == [prior["values"][i][0] for i in ids],
        "different outcomes",
    )
    answer = read(Path(r["report"]))
    check = invoke("audit", "audit", r["report"])
    require(
        check["consistent"] and check["decision_replay"] and answer["status"] == "passed", "audit"
    )
    pick = answer["decisions"][-1]["proposal"]
    used = [answer["programs"][pick[k]] for k in ("yes", "no")]
    require(set(used) == {ORIGINALS[1], THIRD}, "expected one original and one discarded trial")
    if certify:
        gate = root / "acceptance.json"
        atomic(
            gate,
            {
                "version": 1,
                "goal": "Integer grid and reserved arguments",
                "timeout": 300,
                "checks": {
                    "independent": ["{python}", "-B", "-c", f"later={case['gate']!r}\n" + EXTRA]
                },
                "paths": [PATH],
            },
        )
        evidence = invoke("certified", "certify", r["report"], "--gate", str(gate))
        require(
            evidence["new_over_failed_pool"]
            and len(evidence["confirmations"]) == 2
            and {x["tree"] for x in evidence["inputs"]} == set(ORIGINALS)
            and set(evidence["contributors"]["programs"]) == set(used),
            "failed controls",
        )
    t = clock()
    git(repo, "apply", "--check", r["patch"])
    git(repo, "apply", r["patch"])
    solution = sha(unit(file.read_text()))
    require(
        solution == answer["records"][-1]["tree"] and solution not in prior["keys"],
        "wrong or already known source",
    )
    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-B", "-c", f"later={case['gate']!r}\n" + EXTRA],
            cwd=repo,
            timeout=600,
            check=True,
            capture_output=True,
        )
        require(result.stdout.strip() == b"128 262144", "independent grade")
    cost["verification"] = spent(t)
    summary = {
        "trace": [[t["role"], t["tree"], t["passed"]] for t in parent["trace"]],
        "solution": solution,
        "bytes": file.stat().st_size,
        "test_processes": r["test_processes"],
        "audit": check,
        "programs": answer["programs"],
        "decisions": answer["decisions"],
        "measurements": answer["records"],
        "charge": answer["cost"],
        "cost": cost,
        "public": 18,
        "reserved": 128,
        "grid": 64**3,
        "repeats": 2,
        "total": spent(start),
    }
    atomic(root / "summary.json", summary)
    print(summary["total"], summary["bytes"], check, pick)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--certify", action="store_true", help="also grade the base and submissions")
    args = p.parse_args()
    run(args.folder.resolve(), certify=args.certify)
