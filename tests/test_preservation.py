"""A working fix that broke another contract is a pair of useful versions."""

from __future__ import annotations

import contextlib
import importlib.util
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

    @skipUnless(importlib.util.find_spec("pytest"), "optional pytest adapter")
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

    def test_marker_at_operand_after_an_earlier_side_effect(self):
        self.install(CART.replace("cart[0]", "cart.pop()"), CART_TEST, ((" + 10", " + 5"),))
        result = self.invoke()
        self.assertEqual(result["repair"]["guard"], "member")
        self.assertNotIn("other_conditions", result)
        self.assertNotIn("_mosaic", Path(result["patch"]).read_text())
        self.assertEqual(result["preservation"]["version"], 2)
        self.assertNotEqual(
            result["preservation"]["event"]["tree"], result["preservation"]["programs"][1]
        )

    def test_challenge_uses_an_equally_supported_alternative(self):
        self.install(CART, CART_TEST, ((" + 10", " + 5"),))
        result = self.invoke()
        self.assertEqual(result["repair"]["guard"], "member")
        self.assertEqual(result["other_conditions"], ["cart"])
        self.assertIn("challenge", describe(result))
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            status = main(result["challenge"][1:] + ["--json"])
        self.assertEqual(status, 0, err.getvalue())
        challenge = json.loads(out.getvalue())
        self.assertEqual(challenge["basis"], "passing_programs")
        self.assertEqual(challenge["status"], "difference")
        self.assertEqual(challenge["exploration"][0]["status"], "passed")
        cart, member = challenge["arguments"]
        self.assertNotEqual(bool(cart), bool(member))
        self.assertEqual(self.path.read_text(), self.base)

    def test_one_worker_supplies_the_repair_despite_two_complementary_inputs(self):
        self.install(SHIP, ORDERS, ((SHIP, FIRST), (SHIP, SECOND)))
        result = self.invoke()
        report = json.loads(Path(result["report"]).read_bytes())
        self.assertEqual(result["repair"]["kind"], "fallback")
        self.assertFalse(report["cross_run_required"])
        self.assertEqual(len(report["preservation"]["programs"]), 2)
        self.assertEqual(
            {n for runs in report["donors"].values() for n in runs}, {report["snapshots"][1]["run"]}
        )
        with Ledger(self.folder) as ledger:
            self.assertTrue(audit(ledger, Path(result["report"]))["consistent"])

    def test_unimported_incomplete_file_does_not_hide_valid_repair(self):
        self.install(SHIP, ORDERS, ((SHIP, FIRST), (SHIP, SECOND)))
        temp = self.repo / "pending.py"
        temp.write_text("mode = 0\n")
        git(self.repo, "add", "pending.py")
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "Draft",
        )
        temp.write_text("mode = function(\n")
        extra = git(self.repo, "diff", "--", "pending.py")
        temp.write_text("mode = 0\n")
        patch = Path(self.patches[1])
        patch.write_bytes(patch.read_bytes() + extra)
        result = self.invoke()
        self.assertEqual(result["status"], "recovered")
        self.assertEqual(result["preservation"]["reset_to_base"], ["pending.py"])
        self.assertNotIn(b"pending.py", Path(result["patch"]).read_bytes())
        self.assertEqual(temp.read_text(), "mode = 0\n")


CART = """def take(cart):
    return cart[0] if cart else 0

def quote(cart, member):
    return take(cart) + 10
"""
CART_TEST = """import unittest
from price import quote
class Checkout(unittest.TestCase):
    def test_eligible(self):
        self.assertEqual(quote([100], True),105)
    def test_standard(self):
        self.assertEqual(quote([], False),10)
"""
SHIP = """def rate(priority, n):
    return 0
"""
FIRST = """def rate(priority, n):
    return 5 * n * 2
"""
SECOND = """def rate(priority, n):
    if priority:
        return 15 * n
    else:
        return 0
    return n * 10
"""
ORDERS = """from price import rate
import unittest
class Orders(unittest.TestCase):
    def test_standard(self):
        self.assertEqual(rate(False,3),30)
    def test_urgent(self):
        self.assertEqual(rate(True,2),30)
    def test_one(self):
        self.assertEqual(rate(True,1),15)
"""
