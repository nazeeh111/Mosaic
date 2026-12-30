"""Budgeted history search. Never turn an unmeasured program into a failed input."""

import unittest

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.quick import regions, schedule
from mosaic.separation import hypotheses


class Quick(unittest.TestCase):
    def test_single_module_uses_functions_with_opaque_test_labels(self):
        text = "def φ():\r\n    return 0\r\n\r\nclass Rules:\r\n    def second(self):\r\n        return 0\r\n"
        base = {"a.py": text}
        left = {"a.py": text.replace("return 0", "return 1", 1)}
        right = {"a.py": text.replace("        return 0", "        return 1")}
        space = Space(base, [left, right])
        self.assertEqual(len(schedule(space)), 2)
        observed = []

        def measure(tree, role):
            observed.append((tree, role))
            return {"passed": 3 if tree["a.py"].count("return 1") == 2 else 0}

        out = solve(space, ["opaque", "other"], measure, method="quick", budget=1)
        self.assertEqual(out["status"], "recovered")
        self.assertEqual(
            observed, [(base, "base"), ({"a.py": text.replace("return 0", "return 1")}, "search")]
        )
        self.assertEqual(out["trace"][-1]["decision"]["regions"], 2)

    def test_uncertain_syntax_or_shared_import_keeps_whole_file(self):
        for src in (
            "import sys\n\ndef f(): return 0\ndef g(): return 0\n",
            "def f(: return 0\ndef g(): return 0\n",
        ):
            sp = Space({"a.py": src}, [{"a.py": src.replace("0", "1").replace("sys", "math")}])
            self.assertEqual(regions(sp, "a.py", sp.full), [sp.full])

    def test_missing_answers_do_not_identify_a_winner(self):
        # The first group has two distinct positive versions. Only the
        # second group fits the stronger one-winning-version hypothesis.
        obs = {0: 0, 5: 1, 6: 1}
        _, choices, ambiguous, fixed = hypotheses([3, 4], ["a"], obs, {}, unique=True)
        self.assertEqual((choices, ambiguous, fixed), ({3: 0, 4: 1}, 0, {4: 4}))
        _, choices, ambiguous, fixed = hypotheses([3, 4], ["a"], obs, {6: 1}, unique=True)
        self.assertEqual((choices, ambiguous, fixed), ({3: 1, 4: 1}, 1, {}))
        # If each region has multiple passing versions the weaker
        # explanation remains possible in both.
        _, possible, _, _ = hypotheses([3, 12], ["a"], {0: 0, 5: 1, 10: 1}, {}, unique=True)
        self.assertEqual(possible, {3: 1, 12: 1})

    def test_zero_budget_skips_even_a_passing_original(self):
        space = Space({"x": None}, [{"x": "works"}])

        def check(tree, role):
            return {"passed": int(bool(tree["x"]))}

        zero = solve(space, ["q"], check, method="quick", budget=0)
        self.assertEqual(len(zero["trace"]), 1)
        self.assertIsNone(zero["winner"])
        self.assertFalse(zero["exhaustive"])
        one = solve(space, ["q"], check, method="quick", budget=1)
        self.assertEqual((one["status"], one["attempts"]), ("selected", 1))

    def test_never_spends_or_credits_untested_history(self):
        base = {k: None for k in ("a", "b", "c", "d")}
        versions = [{**base, k: str(i)} for k in base for i in range(20)]
        space = Space(base, versions)
        for budget in range(4):
            out = solve(
                space, ["unknown"], lambda t, r: {"passed": 0}, method="quick", budget=budget
            )
            self.assertEqual(len(out["trace"]), 1 + budget)
            self.assertFalse(out["exhaustive"])
            self.assertIsNone(out["winner"])
            self.assertEqual(out["residual"]["missing"], ["unknown"])
