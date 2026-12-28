import unittest

from bench.alignment_screen import compare, describe

PATCH = """--- a/q.py
+++ b/q.py
@@ -8,2 +8,4 @@
 α = 5
+x = {x}
+y = {y}
 z = 0
"""


class AlignmentScreen(unittest.TestCase):
    def test_no_context_and_context_agree_on_insertions(self):
        a = describe(PATCH.format(x=1, y=0))
        b = describe("--- a/q.py\n+++ b/q.py\n@@ -8,0 +9,2 @@\n+x = 0\n+y = 1\n")
        self.assertEqual(a, {(("q.py", 9, 0, ""), "x = 1\ny = 0\n")})
        (pair,) = compare({"one": a, "two": b})
        self.assertEqual(pair["pair"], ["one", "two"])
        self.assertTrue(pair["matched"])
        self.assertEqual(len(pair["options"]), 2)

    def test_distinguish_nearby_locations_and_disagreement_elsewhere(self):
        a = describe(PATCH.format(x=1, y=0))
        b = describe(PATCH.format(x=0, y=1).replace("-8,2", "-9,2"))
        self.assertEqual(compare({"one": a, "two": b}), [])
        c = describe(PATCH.format(x=0, y=1) + "@@ -20 +22 @@\n-β = 6\n+β = 8\n")
        self.assertIn((("q.py", 20, 4, "6"), "8"), c)
        self.assertFalse(compare({"one": a, "two": c})[0]["matched"])

    def test_reject_truncated_ranges(self):
        with self.assertRaises(ValueError):
            describe(PATCH.format(x=0, y=1).replace("-8,2", "-8,7"))
