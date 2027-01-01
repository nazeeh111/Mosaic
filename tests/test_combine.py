"""An unhelpful-looking third version unlocks a complete Git repair."""

import contextlib
import io
import json
from pathlib import Path

from test_engine import Project

from mosaic.cli import main
from mosaic.combine import implementation
from mosaic.engine import recover, verify
from mosaic.execution import discover
from mosaic.labels import examples
from mosaic.workspace import git

TESTS = """import unittest
from periods import duration
class Test(unittest.TestCase):
    def test_low(self): self.assertEqual(duration(-1,2,6),2)
    def test_high(self): self.assertEqual(duration(9,2,6),6)
    def test_middle(self): self.assertEqual(duration(5,2,6),5)
    def test_grid(self):
        for x in range(-6,9):
            for lo in range(-3,5):
                for hi in range(lo,5):
                    expected=lo if x<lo else hi if x>hi else x
                    self.assertEqual(duration(x,lo,hi),expected)
"""


def tree(expr):
    return {
        "periods.py": f'def duration(x, lo, hi):\n    """Respect both bounds."""\n    return {expr}\n'
    }


class Reconcile(Project):
    def project(self, reject=False):
        tests = self.repo / "tests"
        tests.mkdir()
        other = (
            "    def test_reject(self): self.assertEqual(duration(30, 2, 6), 8)\n" if reject else ""
        )
        (tests / "test_dates.py").write_text(TESTS + other)
        (self.repo / "periods.py").write_text(tree("-100")["periods.py"])
        git(self.repo, "add", "tests", "periods.py")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "duration",
        )
        spec = discover(self.repo, "HEAD", ["periods.py"], "Respect bounds", "tests", None, 240)
        log = self.create(self.root / "durations", spec)
        for donor in ("lo", "hi"):
            log.record(donor, "final", tree(donor))
        self.data = self.root / "limits.json"
        self.data.write_text(
            json.dumps([{"args": [x, 2, 6], "expected": y} for x, y in ((-1, 2), (5, 5), (9, 6))])
        )
        self.command = ["--state", str(log.state), "combine", "periods.py:duration", str(self.data)]
        return log

    def cli(self, args, expected):
        with (
            contextlib.redirect_stdout(io.StringIO()) as result,
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            rc = main(args)
        self.assertEqual(rc, expected, errors.getvalue() or result.getvalue()[:650])
        return json.loads(result.getvalue()) if expected != 2 else errors.getvalue()

    def test_contribution_is_checked_against_the_current_history(self):
        log = self.project()
        r, _ = recover(log, budget=0)
        self.assertIsNone(r["winner"])
        partial = self.cli(self.command, 1)
        self.assertEqual(partial["status"], "missing")
        self.assertEqual(partial["witness"], [1, 1])
        self.assertEqual(partial["requirements"]["1"], "==")
        self.assertNotIn("patch", partial)
        task = Path(partial["next"])
        self.assertEqual(json.loads(task.read_bytes())["check"], partial["check"])
        self.assertTrue(
            self.cli(["--state", str(log.state), "audit", partial["receipt"]], 0)["decision_replay"]
        )
        command = partial["check"][1:-1] + [str(self.repo)]
        self.assertEqual(command[-2], "--worktree")
        file = self.repo / "periods.py"
        file.write_text(tree("lo-1")["periods.py"])
        other = self.cli(command, 1)
        self.assertFalse(other["contribution"]["met"])
        self.assertIn(1, other["contribution"]["misses"])
        bad = command.copy()
        bad[bad.index("--request") + 1] = "changed"
        self.assertIn("request", self.cli(bad, 2))
        file.write_text(tree("x")["periods.py"])
        self.assertFalse(verify(log, tree("x"))["passed"])
        receipt = self.cli(command, 0)
        self.assertTrue(receipt["contribution"]["met"])
        self.assertEqual(receipt["status"], "passed")
        self.assertEqual(receipt["cost"]["recovery_model_calls"], 0)
        self.assertEqual(receipt["cost"]["calls"], 24)
        self.assertEqual(receipt["minimum_workers"], 3)
        self.assertTrue(
            self.cli(["--state", str(log.state), "audit", receipt["receipt"]], 0)["consistent"]
        )
        self.assertEqual(len(receipt["trials"][0]["runs"]), 2)
        gate = self.root / "gate.json"
        gate.write_text(
            json.dumps(
                {
                    "version": 1,
                    "goal": "check other limits",
                    "paths": ["periods.py"],
                    "checks": {
                        "bounds": [
                            "{python}",
                            "-B",
                            "-c",
                            "from periods import duration as f; assert all(f(x,3,8)==min(8,max(3,x)) for x in range(-10,12))",
                        ]
                    },
                }
            )
        )
        second = self.cli(
            ["--state", str(log.state), "certify", receipt["receipt"], "--gate", str(gate)], 0
        )
        self.assertTrue(second["passed"])
        self.assertFalse(second["new_over_failed_pool"])
        self.assertTrue(second["contributors"]["additional_implementation"])
        self.assertEqual(second["votes"], {})
        self.assertEqual(file.read_text(), tree("x")["periods.py"])
        patch = Path(receipt["patch"]).read_bytes()
        fixed = log.ws.apply(patch)
        self.assertTrue(verify(log, fixed, repeat=2, patch=patch)["passed"])
        self.assertIn("Respect both bounds.", fixed["periods.py"])
        self.assertEqual(
            json.loads(Path(receipt["receipt"]).read_bytes())["scope"], partial["scope"]
        )

    def test_refuse_an_interpolant_that_fails_the_original_contract(self):
        log = self.project(reject=True)
        log.record("identity", "final", tree("x"))
        report, _ = recover(log, budget=0)
        self.assertIsNone(report["winner"])
        answer = self.cli(self.command, 1)
        self.assertEqual(answer["status"], "rejected")
        self.assertNotIn("patch", answer)
        self.assertTrue(answer["trials"])
        self.assertTrue(all(t["examples_passed"] for t in answer["trials"]))
        self.assertFalse(Path(answer["receipt"]).with_name("solution.patch").exists())
        self.assertEqual(
            self.cli(["--state", str(log.state), "audit", answer["receipt"]], 0)["status"],
            "rejected",
        )

    def test_detect_automatic_labels_and_do_not_reuse_a_different_domain(self):
        log = self.project()
        recover(log, budget=0)
        command = self.command[:-1]
        plain = self.cli(command, 1)
        self.assertTrue(plain["from_tests"])
        self.assertEqual(plain["example_count"], 3)
        self.assertIn("outside", self.cli([*command, "--simplify", "nonnegative"], 2))
        self.assertIn(
            "request",
            self.cli([*command, "--simplify", "integers", "--request", plain["scope"]], 2),
        )
        proposal = self.cli([*command, "--simplify", "integers"], 1)
        self.assertIn("integers", proposal["check"])
        task = Path(proposal["next"])
        data = json.loads(task.read_bytes())
        data["witness_cells"] = []
        task.write_text(json.dumps(data))
        self.assertIn(
            "contribution task",
            self.cli(["--state", str(log.state), "audit", proposal["receipt"]], 2),
        )

    def test_invalid_examples_and_unsupported_bodies(self):
        path = self.root / "examples.json"
        for raw in (
            "[]",
            '[{"args":[],"expected":true,"expected":false}]',
            '[{"args":[],"expected":0},{"args":[],"expected":false}]',
            '[{"args":[{}],"expected":"name"}]',
            '[{"args":[],"expected":NaN}]',
        ):
            path.write_text(raw)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                examples(path)
        for text in (
            "def f(x): return x",
            "def f(x):\n    return f(x)",
            "def f(*xs):\n    yield xs[0]",
            "@identity\ndef f(x):\n    pass",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                implementation(text, "f")
