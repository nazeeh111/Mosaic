"""A working fix that broke another contract is a pair of useful versions."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from unittest import skipUnless

from test_engine import Project

from mosaic.audit import audit
from mosaic.cli import main
from mosaic.ledger import Ledger
from mosaic.rescue import describe
from mosaic.workspace import digest, git

API = """class Checkout:
    def total(self, order):
        return order.amount
"""
TEST = """import unittest
from price import Checkout

class OldOrder:
    def __init__(self, n):
        self.amount = n

class Discount(OldOrder):
    def subtotal(self):
        return self.amount - 2

class Pricing(unittest.TestCase):
    def test_existing(self):
        self.assertEqual(Checkout().total(OldOrder(10)), 10)
    def test_discount(self):
        self.assertEqual(Checkout().total(Discount(100)), 98)
"""
TEXT = """def title(s):
    return s.lower()
"""
CONFLICT = """import unittest
from price import title

class Styles(unittest.TestCase):
    def test_one(self):
        self.assertEqual(title('energy'), 'ENERGY')
    def test_two(self):
        self.assertEqual(title('mass'), 'MASS')
    def test_three(self):
        self.assertEqual(title('Force'), 'force')
"""


class EndToEnd(Project):
    def install(self, src=API, test=TEST, edits=(("order.amount", "order.subtotal()"),)):
        self.path = self.repo / "price.py"
        self.path.write_text(src)
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_price.py").write_text(test)
        git(self.repo, "add", "price.py", "tests")
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "Order interface",
        )
        self.folder = self.root / "ledger"
        self.patches = []
        for i, (before, after) in enumerate(edits):
            self.path.write_text(src.replace(before, after))
            p = self.root / f"edit-{i}.patch"
            p.write_bytes(git(self.repo, "diff", "--", "price.py"))
            self.patches.append(str(p))
        self.path.write_text(src)
        self.base = src

    def invoke(self, *options, code=0):
        argv = [
            "--state",
            str(self.folder),
            "rescue",
            "--repo",
            str(self.repo),
            "--timeout",
            "180",
            "--json",
            "--preserve",
            *self.patches,
            *options,
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            status = main(argv)
        self.assertEqual(status, code, err.getvalue() or out.getvalue()[:700])
        self.assertEqual(self.path.read_text(), self.base)
        return json.loads(out.getvalue())

    def test_real_git_patch_and_replay(self):
        self.install()
        result = self.invoke("--source-errors")
        self.assertEqual(result["status"], "recovered")
        self.assertTrue(result["new_over_failed_pool"])
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(result["test_processes"], 7)
        self.assertIn("hasattr(order, 'subtotal')", describe(result))
        patch = Path(result["patch"]).read_bytes()
        git(self.repo, "apply", "--check", "-", data=patch)
        self.assertNotIn(b"test_discount", patch)
        self.assertNotIn(b"Discount", patch)
        with Ledger(self.folder) as ledger:
            report = Path(result["report"])
            self.assertTrue(audit(ledger, report)["consistent"])
            data = json.loads(report.read_bytes())
            self.assertEqual(len(data["confirmations"]), 2)
            self.assertEqual(data["cost"]["recovery_model_calls"], 0)
            # A valid directory name cannot rescue a forged profile summary.
            data["preservation"]["cuts"] += 1
            copy = report.parent.parent / digest(data)[:20]
            copy.mkdir()
            (copy / "report.json").write_text(json.dumps(data))
            (copy / "solution.patch").write_bytes(patch)
            with self.assertRaisesRegex(ValueError, "preservation"):
                audit(ledger, copy / "report.json")
        again = self.invoke("--source-errors")
        self.assertEqual(again["attempts"], 0)
        self.assertTrue(again["preservation"]["event"]["cached"])
        self.assertEqual(again["test_processes"], 4)
        self.assertEqual(Path(again["patch"]).read_bytes(), patch)

    @skipUnless(__import__("importlib.util").util.find_spec("pytest"), "optional pytest adapter")
    def test_pytest(self):
        self.install()
        result = self.invoke("--source-errors", "--runner", "pytest")
        self.assertEqual(result["status"], "recovered")
        self.assertTrue(result["audited"])

    def test_no_guard_from_the_test_strings(self):
        self.install(TEXT, CONFLICT, (("s.lower()", "s.upper()"),))
        result = self.invoke(code=1)
        self.assertEqual(result["attempts"], 0)
        self.assertEqual(result["status"], "no_proposal")
        self.assertIn("shares every observed context", describe(result))
        task = json.loads(Path(result["next"]).read_bytes())
        (core,) = task["shared_contexts"]
        self.assertTrue(core["minimum"])
        self.assertEqual(len(core["shared_with"]), 1)
        self.assertEqual(task["missing"], [core["failure"]])
        self.assertIn("reproduce", task)
        self.assertEqual(result["scope"], "observed")
