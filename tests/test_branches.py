"""Exercise the branch operation independently and via the installed command's engine."""

import json
import shutil
import unittest

from test_engine import SPEC, Project

from mosaic.audit import audit
from mosaic.branches import alternatives, propose
from mosaic.edits import Space
from mosaic.engine import recover
from mosaic.execution import discover
from mosaic.workspace import digest, git

FILE = "code_under_test.py"
BASE = """def collect(items):
    if len(items) == 1:
        val = items[0]
    else:
        # Keep the sequence.
        val = tuple(items)
    return val
"""


def snapshots(base):
    for expression in ("isinstance(items, tuple)", "len(items) == 1 and isinstance(items, tuple)"):
        yield {FILE: base.replace("len(items) == 1", expression)}


def make(base=BASE, **options):
    return Space({FILE: base}, list(snapshots(base)), simplify=True, **options)


class BranchTests(unittest.TestCase):
    def test_exact_rewrite_comments_endings_and_coordinates(self):
        for newline in ("\n", "\r\n"):
            space = make(BASE.replace("\n", newline))
            first, second = space.branches
            self.assertEqual(space.branches[first]["retain"], "else")
            self.assertEqual(space.branches[second]["retain"], "then")
            self.assertEqual(space.inputs(first), 0)
            self.assertFalse(space.valid(first | second))
            self.assertEqual(
                space.render(first)[FILE],
                "def collect(items):\n    # Keep the sequence.\n    val = tuple(items)\n    return val\n".replace(
                    "\n", newline
                ),
            )

    def test_exclude_ambiguous_or_unsupported_placements(self):
        for text in (
            BASE.replace("val =", "obj.val ="),
            BASE.replace("val = items[0]", "return items[0]"),
            BASE.replace("    if", "    global val\n    if"),
            BASE.replace("    if", "    nonlocal val\n    if"),
            BASE.replace("val = tuple", "other = tuple"),
            BASE.replace("def collect(items):", "class X:"),
        ):
            with self.subTest(text=text):
                self.assertFalse(make(text).branches)
        base = BASE.replace("tuple(items)", '"""a\n        b"""')
        self.assertEqual([c.keep for c, _ in alternatives(make(base))], ["then"])

    def test_duplicate_versions_and_invalid_dependencies_do_not_vote(self):
        first = next(snapshots(BASE))
        self.assertFalse(Space({FILE: BASE}, [first, first], simplify=True).branches)
        space = Space(
            {FILE: BASE, "tag": "unchanged"},
            [{**s, "tag": "changed"} for s in snapshots(BASE)],
            {FILE: ["tag"]},
            simplify=True,
        )
        self.assertTrue(space.branches)
        self.assertFalse(any(space.valid(m) for m in space.branches))
        rows = {0: 0, **dict.fromkeys(space.originals, 1)}
        self.assertEqual(list(propose(space, rows, {}, 3, lambda _: self.fail())), [])

    def test_prioritize_only_visited_sites_with_two_improvements(self):
        space = make()
        a, b = space.originals
        rows = {0: 0, a: 1, b: 1}
        for entries, incomplete in [(rows, {a: 1}), ({**rows, b: 0}, {}), ({**rows, b: 2}, {})]:
            self.assertEqual(
                list(propose(space, entries, incomplete, 3, lambda _: self.fail())), []
            )
        for profile in (None, {}, {FILE: {"7": 2}}, {FILE: {"3": 1}}):
            self.assertFalse(list(propose(space, rows, {}, 3, lambda _, data=profile: data)))
        observed = []

        def observe(mask):
            observed.append(mask)
            return {FILE: {"2": 3}}

        proposals = list(propose(space, rows, {}, 3, observe))
        self.assertEqual(observed, [0])
        self.assertEqual([m for m, _ in proposals], list(space.branches))
        for _, reason in proposals:
            self.assertEqual(reason["missing"], 2)
            self.assertEqual(reason["voters"], sorted((a, b)))


class BranchRecovery(Project):
    def test_gate_and_replay_distinguish_support_from_donations(self):
        (self.repo / FILE).write_text(BASE)
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_collect.py").write_text("""import unittest
from code_under_test import collect

class Behavior(unittest.TestCase):
    def test_list(self): self.assertEqual(collect([4]), (4,))
    def test_tuple(self): self.assertEqual(collect((4,)), (4,))
""")
        git(self.repo, "add", FILE, "tests")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-qm",
            "conditional",
        )
        task = discover(self.repo, "HEAD", SPEC["paths"], "keep shape", "tests", None, 60)
        log = self.create(self.root / "conditional", task)
        for i, tree in enumerate(snapshots(BASE)):
            log.record(f"run-{i}", "input", tree)
        log.record("duplicate", "input", tree)
        report, out = recover(log, coverage=True, budget=1)
        self.assertEqual(report["status"], "recovered")
        self.assertTrue(report["new_over_failed_pool"])
        self.assertFalse(report["cross_run_required"])
        self.assertEqual(report["donors"], {})
        self.assertEqual(report["cost"]["profiles"], 1)
        reason = report["trace"][-1]["decision"]
        self.assertEqual(reason["arm"], "simplify")
        self.assertEqual(len(reason["voters"]), 2)
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])

        def reject(change, cause):
            altered = {**report, **change}
            other = out.with_name(digest(altered)[:20])
            shutil.copytree(out, other)
            (other / "report.json").write_text(json.dumps(altered))
            with self.assertRaisesRegex(ValueError, cause):
                audit(log, other / "report.json")

        reject({"branches": {}}, "branch support")
        reject({"donors": {"1": ["run-0"]}}, "provenance")
        reject({"cross_run_required": True}, "cross-run")
