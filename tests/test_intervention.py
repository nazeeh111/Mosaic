"""Independent endpoint truth tables for contrast experiments."""

import itertools
import unittest

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.intervention import intervene, signatures


def panel(n):
    base = {"values.py": "".join(f"x{i} = 0\n" for i in range(n))}
    return Space(base, [{"values.py": base["values.py"].replace("= 0", "= 1")}])


class Intervention(unittest.TestCase):
    def test_logarithmic_bound_for_all_small_signed_assignments(self):
        # Literal 1 needs the edit, -1 forbids it, 0 ignores it. The
        # algorithm sees Boolean results only. No file assignments.
        for n in range(2, 7):
            s = panel(n)
            self.assertEqual(len(s.items), n)
            for needs in itertools.product((-1, 0, 1), repeat=n):
                if 1 not in needs or -1 not in needs:
                    continue

                def measure(mask, needs=needs):
                    return sum(
                        1 << i
                        for i, v in enumerate(needs)
                        if not v or bool(mask & (1 << i)) == (v == 1)
                    )

                rows = {0: measure(0), s.full: measure(s.full)}
                for _ in range((n - 1).bit_length() + 1):
                    step = intervene(s, needs, rows, {}, set(rows))
                    self.assertIsNotNone(step, needs)
                    m, why = step
                    self.assertEqual(why["arm"], "intervene")
                    rows[m] = measure(m)
                    if rows[m] == (1 << n) - 1:
                        break
                self.assertIn((1 << n) - 1, rows.values(), needs)

    def test_joint_question_is_not_limited_by_file_boundaries(self):
        base = {"x": "a = 0\nb = 0\nc = 0\nd = 0\n"}
        versions = [
            {"x": base["x"].replace("a = 0", "a = 1").replace("b = 0", "b = 1")},
            {"x": base["x"].replace("c = 0", "c = 1").replace("d = 0", "d = 1")},
        ]
        s = Space(base, versions)

        def check(tree, role):
            data = tree["x"]
            ok = [t in data for t in ("a = 1", "b = 0", "c = 0", "d = 1")]
            return {"passed": sum(1 << i for i, v in enumerate(ok) if v)}

        r = solve(s, list("abcd"), check, method="intervene", budget=2)
        self.assertEqual(len(r["trace"][3]["decision"]["questions"]), 2)
        self.assertEqual(r["status"], "recovered")
        self.assertEqual(r["attempts"], 2)
        self.assertEqual(s.render(r["winner"])["x"], "a = 1\nb = 0\nc = 0\nd = 1\n")

    def test_missing_and_contradictory_evidence(self):
        self.assertEqual(list(signatures({0: 0, 1: 1, 2: 1}, {})), [])
        self.assertEqual(list(signatures({0: 0, 1: 1, 2: 1}, {2: 2})), [(1, 1, 0)])
        self.assertEqual(list(signatures({0: 0, 1: 1}, {1: 2})), [])
        s = panel(2)
        s.needs = [(1, 2), (2, 1)]
        self.assertIsNone(intervene(s, ["a", "b"], {0: 1, 3: 2}, {}, {0, 3}))

    def test_joint_interaction_requires_real_execution(self):
        s = panel(3)

        def check(tree, role):
            t = tree["values.py"]
            return {"passed": int("x0 = 1" in t) | 2 * int("x2 = 0" in t)}

        r = solve(s, ["a", "b", "unseen"], check, method="intervene", budget=5)
        self.assertIsNone(r["winner"])
        self.assertIn("unseen", r["residual"]["missing"])
        self.assertTrue(all(t["passed"] != 7 for t in r["trace"]))
