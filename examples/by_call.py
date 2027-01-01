"""Recover from a single failing test that gives no literal answers."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from quickstart import ROOT, call

BASE = """def units(milli):
    \"\"\"Round thousandths to the nearest unit. Ties go away from zero.\"\"\"
    return 0
"""
TEST = """import unittest
from amounts import units


class Rounding(unittest.TestCase):
    def test_contract(self):
        # Call every input before checking the property. Both patches
        # visit the same places, and neither passes the one test.
        observed = [(n, units(n)) for n in range(-2500, 2501, 250)]
        for amount, rounded in observed:
            gap = abs(rounded * 1000 - amount)
            self.assertLessEqual(gap, 500)
            if gap == 500:
                self.assertGreater(abs(rounded * 1000), abs(amount))
"""
GRADE = """from decimal import Decimal, ROUND_HALF_UP
from amounts import units

for amount in range(-100000,100001):
    expected = int((Decimal(amount)/1000).to_integral_value(rounding=ROUND_HALF_UP))
    actual = units(amount)
    if type(actual) is not int or actual != expected:
        raise ValueError((amount,actual,expected))
print(200001)
"""


def run(command, root):
    repo = root / "sample"
    repo.mkdir()

    def git(*args):
        return call(
            [
                "git",
                "-c",
                "user.name=Offline",
                "-c",
                "user.email=demo@localhost",
                "-c",
                "commit.gpgSign=false",
                *args,
            ],
            repo,
        )

    def mosaic(*args):
        return json.loads(call([*command, "--state", str(root / ".mosaic"), *map(str, args)], ROOT))

    (repo / "tests").mkdir()
    (repo / "tests/test_amounts.py").write_text(TEST)
    file = repo / "amounts.py"
    file.write_text(BASE)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "Round thousandths")
    patches = []
    for label, expr in [("up", "(milli + 500) // 1000"), ("down", "-((-milli + 500) // 1000)")]:
        file.write_text(BASE.replace("return 0", "return " + expr))
        path = root / (label + ".patch")
        path.write_text(git("diff", "--", "amounts.py"))
        patches.append(path)
    file.write_text(BASE)
    # Give the ordinary source combination stage no new trials. This isolates
    # what can be learned from the failing test using the two submitted bodies.
    r = mosaic("rescue", *patches, "--repo", repo, "--budget", 0, "--by-call", "--json")
    if git("status", "--porcelain") or r["status"] != "recovered":
        raise ValueError("unexpected rescue state")
    report = json.loads(Path(r["report"]).read_bytes())
    audit = mosaic("audit", r["report"])
    if not (
        audit["decision_replay"]
        and audit["consistent"]
        and all(row["passed"] == 0 for row in report["records"][:-1])
        and report["records"][-1]["passed"] == 1
    ):
        raise ValueError("inconsistent history")
    print("Every version failed the single original test.")
    for i, step in enumerate(report["decisions"], 1):
        print(f"Trial {i}   {step['remaining']} choices left   {step['proposal']['condition']}")
    # Keep the oracle out of both the project and the search contract.
    gate = root / "acceptance.json"
    gate.write_text(
        json.dumps(
            {
                "version": 1,
                "goal": "Match decimal rounding on both sides of zero",
                "paths": ["amounts.py"],
                "checks": {"decimal": ["{python}", "-B", "-c", GRADE]},
            },
            indent=2,
        )
    )
    result = mosaic("certify", r["report"], "--gate", gate)
    if (
        not result["new_over_failed_pool"]
        or len(result["inputs"]) != 2
        or len(result["confirmations"]) != 2
    ):
        raise ValueError("the gate did not separate the patch from both inputs")
    (root / "certification.json").write_text(json.dumps(result, indent=2) + "\n")
    git("apply", "--check", r["patch"])
    git("apply", r["patch"])
    print("\n" + file.read_text())
    print("The separate gate rejected the base and both submissions.")
    print("The patch matched decimal rounding on 200,001 amounts twice.")
    print(f"Recovery processes including discovery and profiles   {r['test_processes']}")
    print("Additional gate processes   5")
    print("Model calls during recovery   " + str(r["cost"]["recovery_model_calls"]))
    (root / "result.json").write_text(json.dumps(r, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--keep", type=Path, help="preserve everything in a new directory")
    p.add_argument("--installed", action="store_true", help="use the mosaic executable on PATH")
    args = p.parse_args()
    exe = [sys.executable, "-B", "-m", "mosaic"]
    if args.installed:
        path = shutil.which("mosaic")
        if not path:
            p.error("install Mosaic first")
        exe = [path]
    if args.keep:
        args.keep.mkdir(parents=True)
        run(exe, args.keep.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="by-call-") as temp:
            run(exe, Path(temp))
