"""A single failing equality can contain many distinguishable outcomes."""

import importlib.util
import json
import unittest
from unittest.mock import patch

from test_engine import Project

from mosaic import comparisons, control
from mosaic.audit import audit
from mosaic.edits import Space
from mosaic.engine import recover, solve
from mosaic.execution import discover, evaluate
from mosaic.unittest_probe import comparison, response
from mosaic.workspace import git


def record(mask):
    fields = "".join(f"        {(mask >> i) & 1},  # {i:02d}\n" for i in range(12))
    return {"row.py": "def read():\n    return (\n" + fields + "    )\n"}


def values(mask):
    return tuple((mask >> i) & 1 for i in range(12))


class Choices(unittest.TestCase):
    def test_exhaustive_hidden_effects_and_repeated_observations(self):
        # Every position depends on one edit. Output order disagrees
        # with source order. Duplicate positions impose no extra actions.
        cases = 0
        for size in range(2, 9):
            axes = tuple(1 << i for i in range(size))
            full = sum(axes)
            order = tuple(reversed(axes)) + axes[::2]
            for k in range(1, size + 1):
                groups = tuple(sum(axes[i::k]) for i in range(k))
                bound = (max(g.bit_count() for g in groups) - 1).bit_length() + 1
                for wanted in range(1, full + 1):
                    if wanted in groups:
                        continue

                    def delta(mask, wanted=wanted, order=order):
                        return "".join("1" if b & (mask ^ wanted) else "0" for b in order)

                    table = {m: delta(m) for m in (0, *groups)}
                    for _ in range(bound):
                        ans, _ = comparisons.step(axes, table)
                        self.assertNotIn(ans, table)
                        if ans == wanted:
                            break
                        table[ans] = delta(ans)
                    self.assertEqual(ans, wanted, (size, groups, wanted))
                    cases += 1
        self.assertGreater(cases, 3300)

    def test_no_guess_from_changed_shape_or_inconsistent_explanation(self):
        names = ["read"]
        rows = {0: 0, 1: 0}
        for part in (["read", "other", [1, 0]], ["read", "a", [0, 0, 1]], ["else", "a", [1, 0]]):
            hints = {0: ["read", "a", [1, 1]], 1: part}
            self.assertEqual(comparisons.aligned(rows, {}, hints, 1, names), {0: [1, 1]})
        # The first position only changes if both edits are used together.
        self.assertIsNone(comparisons.step((1, 2), {0: "11", 1: "11", 2: "11", 3: "01"}))
        self.assertIsNone(comparisons.step((1, 2), {0: "11", 1: "01"}))
        self.assertIsNone(
            comparisons.closest(
                rows, {}, {0: ["read", "a", [0, 1]], 1: ["read", "a", [1, 0]]}, 1, names
            )
        )

    def test_no_untrusted_comparator_or_values_in_output(self):
        seen = []

        class Trap:
            def __eq__(self, other):
                seen.append(other)
                raise RuntimeError()

        cycle = []
        cycle.append(cycle)
        for bad in ([Trap(), 1], [list(range(2000))], cycle, {1: 2}, [{"x": Trap()}, None]):
            self.assertIsNone(comparison(bad, bad))
        self.assertEqual(seen, [])
        self.assertIsNone(comparison((1, 2), (1, 2, 3)))
        self.assertIsNone(comparison(["x", "y"], ("y", "x")))
        self.assertIsNone(comparison({"a": 2, "b": 1}, {"a": 1, "z": 0}))
        d = comparison({"a": (3, "private"), "b": None}, {"b": 0, "a": (3, "hidden")})
        self.assertEqual(len(d[1]), 2)
        self.assertTrue(0 < d[1][0] < d[1][1] == 10000)
        self.assertNotIn("private", str(d))
        self.assertNotIn("hidden", str(d))
        self.assertNotEqual(d[0], comparison({"z": (0, 0), "b": 1}, {"b": 0, "z": (1, 0)})[0])
        self.assertEqual(response({"a": False, "b": False}, ["a", *d]), {"a": False, "b": False})

    def test_overlapping_edits_change_the_same_wrong_positions(self):
        # No position matches before both gains are applied. Replaying
        # one edit at a time exposes which of three choices to combine.
        initial = (1, 2, 4)
        space = Space(record(0), [record(m) for m in initial])
        vectors = {0: [100, 80], 1: [40, 50], 2: [60, 30], 4: [150, 80]}

        def measure(tree, role):
            if role == "search":
                self.assertEqual(tree, record(3))
                return {"passed": 1}
            n = next(i for i in vectors if tree == record(i))
            return {"passed": 0, "comparison": ["row", "same", vectors[n]]}

        result = solve(space, ["row"], measure, budget=1)
        self.assertEqual(result["status"], "recovered")
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "compare-pair")

    def test_bounded_symmetric_distances_for_nested_changes(self):
        a = [("error", "TypeError"), (3, 1, "abc"), 1, False]
        b = [("value", [5, 2]), (3, 2, "bcd"), 1, True]
        self.assertEqual(comparison(a, b), comparison(b, a))
        vector = comparison(a, b)[1]
        # "error" and "value" share one letter, the other pair has different types.
        self.assertEqual(vector[0], (9000 + 10000) // 2)
        self.assertTrue(0 < vector[1] < 10000)
        self.assertEqual(vector[2:], [0, 10000])
        self.assertIsNone(comparison([0, 1], [float("nan"), 1]))
        self.assertIsNone(comparison(["a" * 5000, 0], ["b", 1]))

    def test_no_promotion_when_the_real_check_still_fails(self):
        space = Space(record(0), [record(0xAAA), record(0x555)])
        positions = {str(record(n)): n for n in [0, 0xAAA, 0x555]}

        def measure(tree, role):
            # A later assertion is unreachable on both inputs.
            if role == "search":
                return {"passed": 0}
            return {
                "passed": 0,
                "comparison": [
                    "row",
                    "same",
                    list(map(int, format(positions[str(tree)] ^ 0xB37, "012b"))),
                ],
            }

        result = solve(space, ["row"], measure, budget=1)
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "compare")
        self.assertIsNone(result["winner"])
        self.assertEqual(result["status"], "budget")


class RealTests(Project):
    def setup_record(self, answer, runner, *, plain=False):
        tests = self.repo / "tests"
        tests.mkdir()
        module = "from row import read\n"
        if plain:
            module += f"def test_row():\n    assert read() == {answer!r}\n"
        else:
            module += (
                "import unittest\nclass Checks(unittest.TestCase):\n"
                f"    def test_row(self):\n        self.assertEqual(read(), {answer!r})\n"
            )
        (tests / "test_row.py").write_text(module)
        (self.repo / "row.py").write_text(record(0)["row.py"])
        git(self.repo, "add", "--", "row.py", "tests")
        git(
            self.repo,
            "-c",
            "user.name=Demo",
            "-c",
            "user.email=local@localhost",
            "commit",
            "-qm",
            "row",
        )
        spec = discover(
            self.repo, "HEAD", ["row.py"], "restore the fields", "tests", None, 180, runner=runner
        )
        log = self.create(self.root / "record", spec)
        log.record("a", "final", record(0xAAA))
        log.record("b", "final", record(0x555))
        return log

    def check_recovery(self, runner):
        log = self.setup_record(values(0xB37), runner, plain=runner == "pytest")
        r, out = recover(log, budget=4, method="separate", reduce=False)
        self.assertEqual(r["status"], "recovered")
        self.assertEqual(r["attempts"], 4)
        self.assertEqual(r["cost"]["test_processes"], 9)
        self.assertTrue(r["new_over_failed_pool"] and r["cross_run_required"])
        self.assertEqual(r["cost"]["recovery_model_calls"], 0)
        self.assertTrue(all(row["passed"] == 0 for row in r["trace"][:-1]))
        self.assertEqual({row["decision"]["arm"] for row in r["trace"][3:]}, {"compare"})
        self.assertEqual(log.ws.apply((out / "solution.patch").read_bytes()), record(0xB37))
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])
        again, new = recover(log, budget=4, method="separate", reuse=True, reduce=False)
        self.assertEqual(again["tree"], r["tree"])
        self.assertTrue(audit(log, new / "report.json")["decision_replay"])

    def test_unittest_without_coverage_or_extra_test_runs(self):
        self.check_recovery("unittest")

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "optional adapter")
    def test_pytest_rewritten_equality(self):
        self.check_recovery("pytest")

    def test_report_the_actual_remaining_difference_and_recheck_it(self):
        answer = (*values(0xB37)[:11], 2)
        log = self.setup_record(answer, "unittest")
        r, out = recover(log, budget=4, method="separate", reduce=False)
        self.assertIsNone(r["winner"])
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])
        card = out / "next.json"
        task = json.loads(card.read_bytes())
        self.assertEqual(len(task["missing"]), 1)
        self.assertEqual(task["progress"]["positions"], 12)
        self.assertEqual(task["progress"]["different_positions"], [12])
        self.assertEqual(control.reproduce(log, card)["progress"], task["progress"])

        def drift(*args, **kwargs):
            result = evaluate(*args, **kwargs)
            result["comparison"][2] = [1] * 12
            return result

        with (
            patch.object(control, "evaluate", drift),
            self.assertRaisesRegex(ValueError, "comparison"),
        ):
            control.resume_point(log, card)
