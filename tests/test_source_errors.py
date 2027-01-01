"""Distinguish an erroneous implementation from a broken test run."""

import importlib.util
import json
import unittest
from unittest.mock import patch

from test_engine import Project

from mosaic import control
from mosaic.audit import audit
from mosaic.engine import recover
from mosaic.execution import discover, evaluate, execute
from mosaic.ledger import Ledger
from mosaic.rescue import describe, rescue
from mosaic.workspace import git

PYTEST = importlib.util.find_spec("pytest") is not None
SOURCE = """def share():
    return 15 // 0


def read():
    return {}["secret"]
"""
TESTS = """import unittest
import calc

class Jobs(unittest.TestCase):
    def test_division(self):
        self.assertEqual(calc.share(), 3)
    def test_lookup(self):
        self.assertEqual(calc.read(), 2)
"""
PLAIN = """import calc
def test_division():
    assert calc.share() == 3
def test_lookup():
    assert calc.read() == 2
"""


class Crashes(Project):
    def fixtures(self, runner):
        (self.repo / "calc.py").write_text(SOURCE)
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_jobs.py").write_text(TESTS if runner == "unittest" else PLAIN)
        git(self.repo, "add", "tests", "calc.py")
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "jobs",
        )
        args = self.repo, "HEAD", ["calc.py"], "restore both operations", "tests", None, 180
        with self.assertRaisesRegex(ValueError, "discovery failed"):
            discover(*args, runner=runner)
        spec = discover(*args, runner=runner, source_errors=True)
        return self.create(self.root / "trace", spec)

    def check_recovery(self, runner):
        log = self.fixtures(runner)
        log.record("division", "final", {"calc.py": SOURCE.replace("// 0", "// 5")})
        log.record("lookup", "final", {"calc.py": SOURCE.replace("{}", '{"secret": 2}')})
        r, out = recover(log, budget=1, method="separate", coverage=True, reduce=False)
        self.assertEqual(r["status"], "recovered")
        self.assertTrue(r["new_over_failed_pool"] and r["cross_run_required"])
        self.assertEqual(len(r["confirmations"]), 2)
        self.assertEqual(r["cost"]["recovery_model_calls"], 0)
        errors = r["trace"][0]["source_errors"]
        self.assertEqual(
            sorted(errors.values()),
            [["calc.py", 2, "ZeroDivisionError"], ["calc.py", 6, "KeyError"]],
        )
        self.assertNotIn("secret", json.dumps(errors))
        self.assertNotIn("source_errors", r["trace"][-1])
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])
        self.assertEqual((self.repo / "calc.py").read_text(), SOURCE)

    def test_unittest(self):
        self.check_recovery("unittest")

    @unittest.skipUnless(PYTEST, "optional adapter")
    def test_pytest(self):
        self.check_recovery("pytest")

    def test_executable_location_in_handoff_and_reject_changed_reason(self):
        log = self.fixtures("unittest")
        path = self.root / "a.patch"
        path.write_bytes(log.ws.patch({"calc.py": SOURCE.replace("// 0", "// 5")}))
        reply = rescue(
            self.root / "recovery",
            self.repo,
            "HEAD",
            [path],
            [],
            source_errors=True,
            budget=0,
            timeout=180,
        )
        self.assertIn("KeyError at calc.py:6", describe(reply))
        task = control.reproduce(
            log2 := self.enterContext(Ledger(self.root / "recovery")), reply["next"]
        )
        expected = {task["missing"][0]: ["calc.py", 6, "KeyError"]}
        self.assertEqual(reply["source_errors"], expected)
        self.assertEqual(task["source_errors"], expected)

        def drift(*args, **kwargs):
            record = evaluate(*args, **kwargs)
            record["source_errors"][task["missing"][0]][1] += 1
            return record

        with (
            patch.object(control, "evaluate", drift),
            self.assertRaisesRegex(ValueError, "no longer reproduces"),
        ):
            control.resume_point(log2, reply["next"])

    def test_domain_error_must_be_defined_by_the_failing_module(self):
        log = self.fixtures("unittest")
        code = "class InvalidInput(ValueError): pass\ndef read(): return 2\ndef share(): raise InvalidInput()\n"
        verdict = evaluate(log.ws, {"calc.py": code})
        self.assertEqual(list(verdict["source_errors"].values()), [["calc.py", 3, "InvalidInput"]])
        external = code.replace(
            "class InvalidInput(ValueError): pass",
            "from json import JSONDecodeError as InvalidInput",
        ).replace("InvalidInput()", "InvalidInput('bad','',0)")
        self.assertIsNone(evaluate(log.ws, {"calc.py": external})["passed"])

    def check_incomplete(self, runner):
        tests = self.repo / "tests"
        tests.mkdir()
        (self.repo / "calc.py").write_text(SOURCE + "\ndef internal():\n    raise RuntimeError()\n")
        (self.repo / "support.py").write_text(SOURCE)
        (self.repo / "import_time.py").write_text("from calc import read\nread()\n")
        cmd = [
            "{python}",
            "-I",
            "-B",
            "{" + runner + "}",
            "tests",
            "test*.py",
            "--source-errors",
            '["calc.py"]',
        ]
        setups = [
            "def test_run(self): raise KeyError()",
            "def test_run(self): calc.internal()",
            "def test_run(self): support.share()",
            "def test_run(self): import import_time",
            "def test_run(self): pass\n    def tearDown(self): calc.read()",
            "def test_run(self): calc.share()\n    def setUp(self): self.test_run()",
        ]
        for body in setups:
            with self.subTest(body=body):
                (tests / "test_fail.py").write_text(
                    "import unittest,calc,support\nclass Bad(unittest.TestCase):\n    "
                    + body
                    + "\n"
                )
                answer = execute(self.repo, cmd, 180, env={"MOSAIC_ASSERTIONS": "1"})
                self.assertEqual(answer["exit"], 2, answer)
                self.assertFalse(answer["stdout"])

    def test_unittest_unclassified_stays_unknown(self):
        self.check_incomplete("unittest")

    @unittest.skipUnless(PYTEST, "optional adapter")
    def test_pytest_unclassified_stays_unknown(self):
        self.check_incomplete("pytest")
