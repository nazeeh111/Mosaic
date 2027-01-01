"""Trace real unittest and pytest calls. Neither adapter is used during audit."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
from unittest import mock, skipUnless

from test_engine import Project

from mosaic.call_repair import alignment, audit, render
from mosaic.call_source import factor
from mosaic.cli import main
from mosaic.combine import implementation
from mosaic.engine import recover, verify
from mosaic.execution import discover
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

SIGN = """import unittest
from example import magnitude

class Cases(unittest.TestCase):
    def test_debt(self):
        for i in (-3,-2,-1):
            self.assertTrue(magnitude(i)+i==0)

    def test_income(self):
        for i in (2,3,5,9):
            self.assertTrue(magnitude(i)-i==0)

    def test_zero(self):
        self.assertFalse(magnitude(0))
"""
MIXED = """import unittest
from example import magnitude

class Cases(unittest.TestCase):
    def test_grid(self):
        pairs=[(x,magnitude(x)) for x in range(-3,4)]
        self.assertTrue(all(y>=0 and x*x==y*y for x,y in pairs))
"""
PYTEST = """from example import magnitude
import pytest

@pytest.mark.parametrize("number",[-7,-1,0,1,5])
def test_sign(number):
    assert magnitude(number) == abs(number)
"""


def source(expr):
    return {"example.py": f'def magnitude(x):\n    """Convert either sign."""\n    return {expr}\n'}


class ByCall(Project):
    def make(self, tests=SIGN, versions=("-x", "x"), runner="unittest", base="-10"):
        folder = self.repo / "tests"
        folder.mkdir()
        (folder / "test_sign.py").write_text(tests)
        (self.repo / "example.py").write_text(source(base)["example.py"])
        git(self.repo, "add", "example.py", "tests")
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "case",
        )
        spec = discover(
            self.repo, "HEAD", ["example.py"], "Balance", "tests", None, 180, runner=runner
        )
        log = self.create(self.root / "evidence store", spec)
        for i, body in enumerate(versions):
            log.record(f"independent-{i}", "final", source(body))
        parent, _ = recover(log, budget=0)
        self.assertIsNone(parent["winner"])
        self.prefix = ["--state", str(log.state)]
        self.cmd = self.prefix + ["combine", "--by-call"]
        return log

    def invoke(self, cmd, expected=0):
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            code = main(cmd)
        self.assertEqual(code, expected, err.getvalue() or out.getvalue()[:800])
        return json.loads(out.getvalue()) if code != 2 else err.getvalue()

    def test_one_command_and_replay_a_saved_patch_after_a_retry(self):
        log = self.make()
        patches = []
        for i, expr in enumerate(("x", "-x")):
            path = self.root / f"{i}.patch"
            path.write_bytes(log.ws.patch(source(expr)))
            patches.append(str(path))
        args = [
            "--state",
            str(self.root / "direct"),
            "rescue",
            *patches,
            "--by-call",
            "--timeout",
            "180",
            "--repo",
            str(self.repo),
            "--json",
            "--budget",
            "0",
        ]
        first = self.invoke(args)
        self.assertEqual(first["status"], "recovered")
        self.assertTrue(first["branch"]["new_over_failed_pool"])
        self.assertEqual(first["attempts"], 1)
        self.assertEqual(first["test_processes"], first["cost"]["test_processes"] + 1)
        second = self.invoke(args)
        self.assertTrue(second["branch"]["reused"])
        self.assertEqual(second["branch"]["trials"], 0)
        self.assertEqual(first["patch"], second["patch"])
        review = self.invoke([*args[:2], "challenge", second["report"], "--input", "[-8]"])
        self.assertEqual(review["versions"][0], second["branch"]["tree"])

    def test_route_without_literal_answers_or_original_worktree_changes(self):
        log = self.make()
        before = (self.repo / "example.py").read_bytes()
        result = self.invoke(self.cmd)
        self.assertEqual(result["call"], "example.py:magnitude")
        self.assertGreater(result["decisions"][0]["blocked"], 0)
        self.assertEqual(result["cost"]["profiles"], 4)
        self.assertEqual(result["cost"]["test_processes"], 2)
        self.assertEqual(result["cost"]["recovery_model_calls"], 0)
        path = Path(result["patch"])
        patch = path.read_bytes()
        repaired = log.ws.apply(patch)
        self.assertIn("Convert either sign.", repaired["example.py"])
        self.assertTrue(verify(log, repaired, repeat=2, patch=patch)["passed"])
        self.assertEqual(before, (self.repo / "example.py").read_bytes())
        with mock.patch("mosaic.call_repair.collect", side_effect=AssertionError):
            a = self.invoke(self.prefix + ["audit", result["receipt"]])
            self.assertTrue(a["consistent"])
        # A retry must audit and reapply the exact patch with two fresh
        # checks rather than collecting the same call traces again.
        again = self.invoke(self.cmd)
        self.assertTrue(again["reused"])
        self.assertEqual(again["receipt"], result["receipt"])
        self.assertEqual(again["cost"]["profiles"], 0)
        self.assertEqual(again["cost"]["test_processes"], 2)
        self.assertEqual(again["trials"], 0)
        self.assertTrue(result["new_over_failed_pool"])
        path.write_bytes(patch + b"altered")
        self.assertIn("branch files", self.invoke(self.prefix + ["audit", result["receipt"]], 2))

    def test_failures_only_can_learn_from_each_trial(self):
        log = self.make(MIXED, base="0")
        result = self.invoke(self.cmd + ["--trials", "16"])
        history = json.loads(Path(result["receipt"]).read_bytes())["records"]
        self.assertTrue(all(not r["passed"] for r in history if r["role"] == "input"))
        self.assertGreater(len(result["decisions"]), 1)
        pending = [d["remaining"] for d in result["decisions"]]
        self.assertEqual(sorted(set(pending), reverse=True), pending)
        self.assertTrue(audit(log, result["receipt"])["decision_replay"])
        self.assertFalse(any("tokens" in r["facts"] for r in history))
        self.assertTrue(any(v for q in history for v in q["classes"]))

    def test_task_supplies_a_fallback_and_only_executes_the_specialist_on_its_side(self):
        log = self.make(versions=("x",), base="0")
        original = self.invoke(self.cmd, 1)
        self.assertEqual(original["status"], "missing")
        job = json.loads(Path(original["next"]).read_bytes())
        self.assertEqual(job["minimum_observed_checks"], 1)
        self.assertEqual(job["fix"], job["affected_on_fallback"])
        self.assertEqual(job["check"], original["check"])
        cmd = job["check"][1:-1] + [str(self.repo)]
        wrong = cmd.copy()
        wrong[wrong.index("--request") + 1] = "bogus"
        self.assertIn("request", self.invoke(wrong, 2))
        path = self.repo / "example.py"
        path.write_text(source("x - 1")["example.py"])
        rejected = self.invoke(cmd, 1)
        self.assertEqual(rejected["status"], "rejected")
        self.assertNotIn("patch", rejected)
        path.write_text(source("-x if x < 0 else 1 / 0")["example.py"])
        fixed = self.invoke(cmd)
        self.assertEqual(fixed["status"], "passed")
        self.assertEqual(fixed["cost"]["reused_records"], 2)
        self.assertTrue(audit(log, fixed["receipt"])["consistent"])
        self.assertIn("1 / 0", path.read_text())
        self.assertIn("1 / 0", Path(fixed["patch"]).read_text())
        self.assertFalse(verify(log, source("-x"))["passed"])

    @skipUnless(importlib.util.find_spec("pytest"), "requires pytest")
    def test_pytest_parametrized(self):
        log = self.make(PYTEST, runner="pytest")
        result = self.invoke(self.cmd + ["example.py:magnitude"])
        self.assertEqual(audit(log, result["receipt"])["checks"], 5)

    def test_gate_and_rejection_carry_the_exact_branch_into_the_next_task(self):
        log = self.make()
        answer = self.invoke(self.cmd)
        file = Path(answer["receipt"])
        gate = self.root / "gate.json"
        spec = {
            "version": 1,
            "goal": "independent checks",
            "paths": ["example.py"],
            "checks": {
                "extra": [
                    "{python}",
                    "-B",
                    "-c",
                    "from example import magnitude as f; assert all(f(v)==abs(v) for v in range(-32,33))",
                ]
            },
        }
        gate.write_text(json.dumps(spec))
        cmd = [*self.prefix, "certify", str(file), "--gate", str(gate)]
        passed = self.invoke([*cmd, "--checkpoint", "first"])
        self.assertTrue(passed["new_over_failed_pool"])
        self.assertEqual(passed["report"][:20], file.parent.name)
        self.assertEqual(len(passed["inputs"]), 2)
        self.assertEqual(len(passed["confirmations"]), 2)
        self.assertEqual(passed["votes"], {})
        self.assertEqual(passed["contributors"]["programs"], answer["contributors"])
        self.assertTrue(all(not r["passed"] for r in passed["inputs"]))
        spec["checks"]["extra"][-1] = "from example import magnitude; assert magnitude(33)==32"
        gate.write_text(json.dumps(spec))
        child = self.root / "stricter"
        rejected = self.invoke([*cmd, "--refine-to", str(child)], 1)
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rejected["refinement"]["blocked"], [answer["tree"]])
        with Ledger(child) as new:
            _, r = new.previous(answer["tree"], new.ws.fingerprint())
            self.assertFalse(r["checks"]["extra"])
            self.assertEqual(len(new.snapshots()), len(log.snapshots()))
        log.record("newer", "more", source("x+2"))
        self.assertIn("pool changed", self.invoke(cmd, 2))

    def test_challenge_runs_against_the_assembled_tree_and_can_add_a_check(self):
        self.make()
        answer = self.invoke(self.cmd)
        cmd = [*self.prefix, "challenge", answer["receipt"], "--input", "[-8]"]
        result = self.invoke(cmd)
        self.assertEqual(result["basis"], "change_from_failing_base")
        self.assertEqual(result["versions"][0], answer["tree"])
        choice = next(c for c in result["choices"] if answer["tree"] in c["versions"])
        self.assertEqual(choice["result"], {"returns": 8})
        dest = self.root / "from-review"
        checked = self.invoke([*cmd, "--accept", choice["id"], "--to", str(dest)])
        self.assertTrue(checked["extension"]["inherited_rejections"])
        self.assertTrue(dest.is_dir())
        review = self.invoke([*cmd, "--explore", "2"])
        self.assertLessEqual(len(review["exploration"]), 2)

    def test_no_proposal_budget_and_replayed_task_identity(self):
        log = self.make()
        result = self.invoke(self.cmd + ["--trials", "0"], 1)
        self.assertEqual(result["status"], "budget")
        self.assertGreater(result["decisions"][0]["remaining"], 0)
        receipt = Path(result["receipt"])
        row = json.loads(receipt.read_bytes())
        row["decisions"][0]["specialist"]["affected"] = []
        new = receipt.parent.parent / digest(row)[:20]
        new.mkdir()
        (new / "report.json").write_text(json.dumps(row))
        with self.assertRaisesRegex(ValueError, "branch decision"):
            audit(log, new / "report.json")
        self.assertIn("Omit", self.invoke(self.cmd + ["--simplify", "integers"], 2))

    def test_factoring_specializes_to_both_original_bodies(self):
        cases = [
            ("x=-1\nif x<1:\n    return 5\nreturn 4", "x=-1\nif x>1:\n    return 5\nreturn 4"),
            ("a=x*2\nreturn a+1", "a=x*2\nreturn a-1"),
            ("n=x\nn+=3\nreturn n*n", "n=x\nn-=5\nreturn n*n"),
        ]

        def run(lines, value):
            text = "def f(x):\n" + "".join("    " + s + "\n" for s in lines)
            env = {}
            exec(compile(text, "test.py", "exec"), env)  # noqa: S102 - fixed local fixtures
            return env["f"](value)

        for a, b in cases:
            merged = factor(a, b, "x > 0", ("x",))
            self.assertIsNotNone(merged)
            for value in range(-8, 9):
                original = a if value > 0 else b
                self.assertEqual(run(merged, value), run(original.splitlines(), value))
        self.assertIsNone(factor("k = x\nreturn k", "return k", "x > 0", ("x",)))

    def test_alignment_requires_recorded_values_and_a_supported_position(self):
        a = {"classes": [1, 0, 3], "facts": {"visits": [[0, 3]]}}
        b = {"classes": [1, 2, 0], "facts": {"visits": [[0, 3]]}}
        match = alignment([a, b])
        self.assertEqual(match(a), [0b101, 0b001])
        self.assertEqual(match(b), [0b001, 0b011])
        with self.assertRaisesRegex(ValueError, "agreement"):
            match({"classes": [1], "facts": {"visits": [[0, 3]]}})

    def test_inline_scope_collision_keeps_locals_private(self):
        signature, _ = implementation("k = 4\ndef f(x):\n    return x\n", "f")
        rule = {"when": [[["empty", 0], True]], "yes": 0, "no": 1}
        code = render(signature, ["k = 9\nreturn k", "return k+x"], rule)
        self.assertIn("def _mosaic_yes", code)
        space = {}
        exec(compile(code, "test.py", "exec"), space)  # noqa: S102 - trusted test bodies
        self.assertEqual([space["f"](x) for x in (0, 1)], [9, 5])
