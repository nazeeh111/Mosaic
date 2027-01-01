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


class Limits(unittest.TestCase):
    def options(self, a, b, *, prefix="", setup="", version=4):
        head = prefix + "def clip(value, ceiling):\n" + setup

        def build(body):
            return head + "    return " + body + "\n"

        space = table(build("None"), build(a), build(b), version=version)
        return {
            site["operation"]: space.render(bit)["book.py"]
            for bit, site in space.compositions.items()
            if site["kind"] == "limit"
        }

    def test_can_learn_an_upper_or_lower_limit_without_a_shared_condition(self):
        for operand in ("value + ceiling", "ceiling + value", "value - ceiling"):
            texts = self.options("value", operand)
            self.assertEqual(set(texts), {"min", "max"})
            for name in texts:
                env = {}
                exec(texts[name], env)  # noqa: S102 - fixed test functions above
                compare = min if name == "min" else max
                for x in range(-9, 10):
                    for cap in (-8, 0, 3, 7):
                        self.assertEqual(env["clip"](x, cap), compare(cap, x))
        self.assertFalse(self.options("value", "value+ceiling", version=3))

    def test_puts_a_literal_first_and_guards_builtin_and_local_bindings(self):
        texts = self.options("abs(value)", "abs(2 + value)")
        self.assertIn("abs(max(2, value))", texts["max"])
        for prefix, setup in (
            ("max = None\n", ""),
            ("", "    import math as max\n"),
            ("", "    max = ceiling\n"),
        ):
            names = self.options("value", "value+2", prefix=prefix, setup=setup)
            self.assertEqual(set(names), {"min"})
        self.assertFalse(self.options("value", "value+ceiling", setup="    ceiling = 0\n"))
        for operand in (
            "value+value",
            "ceiling-value",
            "value+len(ceiling)",
            "value+True",
            "value+1.0",
            "value+'x'",
        ):
            self.assertFalse(self.options("value", operand))

    def test_uncovered_input_and_two_directions(self):
        header = "def clip(n, limit):\n    return "
        blank = header + "-100\n"
        ordinary = header + "n\n"
        moved = header + "n + limit\n"
        for controls in (((7, 3, 3), (0, 0, 0), (1, 3, 1)), ((1, 3, 3), (0, 3, 3), (9, 3, 9))):
            space = table(blank, ordinary, moved, version=4)

            def check(tree, role, controls=controls):
                env = {}
                exec(tree["book.py"], env)  # noqa: S102 - fixed test functions above
                return {
                    "passed": sum(
                        1 << i for i, (a, b, c) in enumerate(controls) if env["clip"](a, b) == c
                    )
                }

            from mosaic.engine import solve

            result = solve(space, ["unseen", "calibrate", "keep"], check, budget=4)
            self.assertEqual(result["status"], "recovered")
            self.assertTrue(
                all(
                    not row["passed"] & 1
                    for row in result["trace"]
                    if row["role"] in ("base", "input")
                )
            )
            self.assertEqual(space.compositions[result["winner"]]["kind"], "limit")


SINGLE_BASE = "def sample(values, limit):\n    return []\n"
SINGLE_PATCH = "def sample(values, limit):\n    preview = values[:limit]\n    return preview\n"
SINGLE_PROBE = """import json
from book import sample
print(json.dumps({str(k): sample([1,2,3,4],k)==expected for k,expected in [(-2,[1]),(0,[1]),(2,[1,2])]}))
"""


class Single(Project):
    def test_failed_intervention_is_a_trial_and_survives_offline_audit(self):
        path = self.repo / "book.py"
        path.write_text(SINGLE_BASE)
        git(self.repo, "add", "book.py")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "Preview",
        )
        log = self.create(
            self.root / "solo",
            {
                "version": 1,
                "goal": "Always preview the first entry when available",
                "paths": ["book.py"],
                "probe": {
                    "names": ["-2", "0", "2"],
                    "argv": ["{python}", "-B", "-c", SINGLE_PROBE],
                },
            },
        )
        log.record("attempt", "last", {"book.py": SINGLE_PATCH})
        from mosaic.engine import recover

        failed, prior = recover(log, budget=1, compose=True)
        self.assertIsNone(failed["winner"])
        self.assertTrue(audit(log, prior / "report.json")["decision_replay"])
        report, directory = recover(log, budget=8, compose=True, reuse=True)
        self.assertEqual(report["composition_version"], 5)
        self.assertEqual(report["status"], "recovered")
        self.assertEqual(report["cost"]["runs"], 1)
        self.assertEqual(len(log.snapshots()), 1)
        self.assertFalse(report["cross_run_required"])
        self.assertTrue(report["new_over_failed_pool"])
        answer = log.tree(report["tree"])["book.py"]
        self.assertEqual(answer, SINGLE_PATCH.replace("[:limit]", "[:max(1, limit)]"))
        direct = next(t for t in report["trace"] if t["passed"] == 2)
        self.assertEqual(direct["role"], "search")
        decision = next(t["decision"] for t in report["trace"] if t["passed"] == 7)
        self.assertEqual(decision["trial"], direct["mask"])
        self.assertEqual(decision["gained"], 2)
        self.assertTrue(audit(log, directory / "report.json")["decision_replay"])
        self.assertEqual(path.read_text(), SINGLE_BASE)


class SingleRules(unittest.TestCase):
    def test_no_gain_does_not_promote_other_evaluations_in_early_search(self):
        blank = {"book.py": SINGLE_BASE}
        programs = [{"book.py": SINGLE_PATCH}]
        space = Space(blank, programs, compose=True)
        self.assertFalse(Space(blank, programs, compose=True, composition_version=4).compositions)
        (original,) = space.originals
        rows = {original: 4}
        offered = proposals(space, rows, 7)
        first, decision = next(offered)
        self.assertTrue(decision["offset"])
        rows[first] = 4
        self.assertTrue(all(why.get("offset") for _, why in offered))

    def test_no_single_displacement_on_unchanged_or_unrelated_files(self):
        for base, source in (
            ({"one.py": "pass"}, {"one.py": "pass"}),
            ({"one.md": SINGLE_BASE}, {"one.md": SINGLE_PATCH}),
            (
                {"one.py": SINGLE_BASE, "two.py": "pass"},
                {"one.py": SINGLE_PATCH, "two.py": "pass\n"},
            ),
            ({"one.py": SINGLE_PATCH}, {"one.py": "# comment\n" + SINGLE_PATCH}),
        ):
            self.assertFalse(Space(base, [source], compose=True).compositions)
