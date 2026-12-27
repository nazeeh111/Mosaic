"""Optional runner integration. The child interpreter runs in isolated mode."""

import subprocess
import sys
import unittest

from test_engine import SPEC, Project

from mosaic.audit import audit
from mosaic.engine import recover
from mosaic.execution import discover
from mosaic.workspace import git


class PytestAdapter(Project):
    @classmethod
    def setUpClass(cls):
        if subprocess.run(
            [sys.executable, "-I", "-B", "-c", "import pytest"], capture_output=True, check=False
        ).returncode:
            raise unittest.SkipTest("requires pytest in the isolated interpreter")

    def prepare(self, suite, code=None):
        tests = self.repo / "tests"
        tests.mkdir(exist_ok=True)
        (tests / "behavior_test.py").write_text(suite)
        if code:
            (self.repo / "code_under_test.py").write_text(code)
        git(self.repo, "add", "tests", "code_under_test.py")
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "suite",
        )
        return discover(
            self.repo, "HEAD", SPEC["paths"], "Fix behavior", "tests", None, 120, runner="pytest"
        )

    def test_parameterized_regression_and_repair_with_coverage(self):
        base = "def sign(x):\n    return -1\n\n\ndef describe(x):\n    return str(x)\n"
        task = self.prepare(
            """import pytest
from code_under_test import sign,describe

@pytest.mark.parametrize("arg", [2, 3])
def test_sign(arg):
    print("ignored diagnostic")
    assert sign(arg)==1

def test_text():
    assert describe(3)=="3"
""",
            base,
        )
        self.assertEqual(len(task["probe"]["names"]), 3)
        self.assertTrue(any(k.endswith("test_sign[2]") for k in task["probe"]["names"]))
        log = self.create(self.root / "pytest", task)
        correct = base.replace("return -1", "return 1")
        log.record("one", "bad", {"code_under_test.py": correct.replace("str(x)", "int(x)")})
        report, out = recover(log, coverage=True, budget=1)
        self.assertTrue(report["new_over_failed_pool"])
        self.assertEqual(report["cost"]["profile_errors"], 0)
        self.assertEqual(report["trace"][-1]["decision"]["arm"], "transfer")
        self.assertTrue(audit(log, out / "report.json")["consistent"])
        self.assertEqual(
            log.ws.apply((out / "solution.patch").read_bytes())["code_under_test.py"], correct
        )
        self.assertFalse((self.repo / ".pytest_cache").exists())

    def test_does_not_turn_missing_tests_or_a_crash_into_an_assertion(self):
        for code in (
            "import pytest\ndef test_a(): pytest.skip('missing')",
            "def test_b(): raise RuntimeError('setup')",
            "import pytest\n@pytest.fixture\ndef bad():\n    assert False\ndef test_c(bad): pass",
            "import pytest\n@pytest.mark.xfail\ndef test_d(): assert False",
            "import pytest\n@pytest.fixture\ndef bad():\n    yield\n    assert False\ndef test_e(bad): pass",
            "def example(): pass",
        ):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, "discovery failed"):
                self.prepare(code)
