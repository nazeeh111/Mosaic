"""Compose a single expression from two conditional behaviors in a function."""

from __future__ import annotations

import ast
import contextlib
import io
import json
import unittest
from pathlib import Path

from test_engine import Project

from mosaic.audit import audit
from mosaic.cli import main
from mosaic.composition import proposals
from mosaic.control import certify
from mosaic.edits import Space
from mosaic.ledger import Ledger
from mosaic.local_choice import _projects, difference
from mosaic.workspace import git

HEADER = """def pages(items, allow_empty):
    if allow_empty and not items:
        return 0
"""
BASE = HEADER + "    return -1\n"
A = HEADER + "    return (items + 7) // 8\n"
B = HEADER + "    return (items + 8) // 8\n"
GOOD = HEADER + "    return (items + (8 if not items else 7)) // 8\n"
SUITE = """import unittest
from book import pages

class PageCounts(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(pages(0, False),1)
    def test_full(self):
        self.assertEqual(pages(8, False),1)
    def test_opt_out(self):
        self.assertEqual(pages(0, True),0)
"""


def table(base, a, b, version=3):
    return Space(
        {"book.py": base},
        [{"book.py": a}, {"book.py": b}],
        compose=True,
        composition_version=version,
    )


def choices(space):
    return {
        b: space.render(b)["book.py"]
        for b, v in space.compositions.items()
        if v["kind"] == "choice"
    }


class Selections(unittest.TestCase):
    def test_observed_test_selects_at_literal_and_preserves_precedence(self):
        table3 = table(BASE, A, B)
        self.assertFalse(choices(table(BASE, A, B, 2)))
        variants = choices(table3)
        self.assertEqual(len(variants), 2)
        self.assertIn(GOOD, variants.values())
        left, right = table3.originals
        for k in variants:
            site = table3.compositions[k]
            self.assertEqual(site["condition"], "not items")
            self.assertEqual(site["line"], 2)
            self.assertEqual(table3.inputs(k), left | right)
        self.assertFalse(list(proposals(table3, {left: 5, right: 1}, 7)))
        self.assertTrue(list(proposals(table3, {left: 5, right: 3}, 7)))

    def test_unicode_same_method_calls_and_projection_rejects_other_differences(self):
        head = "def pick(θ, strict):\r\n    if strict and θ == 0:\r\n        return -1\r\n"
        src = head + "    return abs(θ)\r\n"
        other = src.replace("abs(θ)", "abs((θ + 1))")
        mixed = src.replace("abs(θ)", "abs(θ if θ == 0 else θ + 1)")
        versions = choices(table(None, src, other))
        self.assertIn(mixed, versions.values())
        lhs, rhs = (ast.parse(q).body[0] for q in (src, other))
        _, _, route = difference(lhs, rhs)
        condition = lhs.body[0].test.values[1]
        self.assertTrue(_projects(mixed, route, lhs, rhs, condition))
        for altered in (
            mixed.replace("-1", "-2"),
            mixed.replace("+ 1", "+ 2"),
            mixed.replace("if θ ==", "if θ !="),
        ):
            self.assertFalse(_projects(altered, route, lhs, rhs, condition))

    def test_no_external_calls_rebinding_or_unrelated_predicate(self):
        for before in (
            "if expensive(x): return 0",
            "if y: return 0",
            "if not x: x += 1",
            "if x[0]: return 1",
            "if obj.x: return 1",
            "if x is None: return (lambda: 0)()",
            "if not x: return [x for x in y]",
        ):
            with self.subTest(before):
                prefix = "def f(x,y):\n    " + before + "\n"
                self.assertFalse(
                    choices(table(None, prefix + "    return x\n", prefix + "    return x+1\n"))
                )
        self.assertFalse(choices(table(BASE, A, B.replace("return 0", "return 3"))))
        self.assertFalse(choices(table(BASE, A, B.replace("not items", "items > 0"))))


class RescueChoice(Project):
    def test_real_patches_preserve_files_and_support_independent_grading(self):
        path = self.repo / "book.py"
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_book.py").write_text(SUITE)
        path.write_text(BASE)
        git(self.repo, "add", "book.py", "tests")
        git(
            self.repo,
            "-c",
            "user.name=Offline",
            "-c",
            "user.email=offline@localhost",
            "commit",
            "-qm",
            "Booklets",
        )
        patches = []
        for i, body in enumerate([A, B]):
            path.write_text(body)
            p = self.root / f"{i}.patch"
            p.write_bytes(git(self.repo, "diff", "--", "book.py"))
            patches.append(str(p))
        path.write_text(BASE)
        state = self.root / "rescue"
        args = [
            "--state",
            str(state),
            "rescue",
            *patches,
            "--compose",
            "--budget",
            "4",
            "--json",
            "--repo",
            str(self.repo),
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            result = main(args)
        self.assertEqual(result, 0, err.getvalue() or out.getvalue()[:300])
        reply = json.loads(out.getvalue())
        self.assertTrue(reply["new_over_failed_pool"])
        self.assertLessEqual(reply["attempts"], 2)
        self.assertEqual(path.read_text(), BASE)
        report = Path(reply["report"])
        with Ledger(state) as log:
            self.assertTrue(audit(log, report)["decision_replay"])
            self.assertEqual(log.ws.apply(Path(reply["patch"]).read_bytes())["book.py"], GOOD)
            gate = {
                "version": 1,
                "goal": "Check all counts",
                "paths": ["book.py"],
                "checks": {
                    "all": [
                        "{python}",
                        "-B",
                        "-c",
                        "from book import pages; assert all(pages(n,b)==max(int(not b),(n+7)//8) for n in range(4097) for b in (True,False))",
                    ]
                },
            }
            proof = certify(log, report, gate)
            self.assertTrue(proof["new_over_failed_pool"])
            self.assertEqual(len(proof["inputs"]), 2)
