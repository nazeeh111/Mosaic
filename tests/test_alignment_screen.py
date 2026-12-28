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


class FrozenScreen(unittest.TestCase):
    def test_archived_counts_and_selection(self):
        from bench.alignment_pool import SCREEN, TASKS, read_gz, selected

        data = read_gz(SCREEN)
        self.assertEqual(selected(data), [t["id"] for t in TASKS.values()])
        for name, total, touched, kept, hits in (
            ("applied", 86, 53, 10, 10),
            ("broader", 2324, 271, 397, 128),
        ):
            rows = data[name]["rows"]
            self.assertEqual(len(rows), touched)
            self.assertEqual(sum(map(len, rows.values())), total)
            self.assertEqual(sum(any(r["matched"] for r in group) for group in rows.values()), hits)
            self.assertEqual(sum(r["matched"] for group in rows.values() for r in group), kept)
            for group in rows.values():
                self.assertEqual(len({tuple(row["pair"]) for row in group}), len(group))
                for row in group:
                    x, y = row["pair"]
                    self.assertLess(x, y)
                    self.assertTrue(row["options"])
                    self.assertEqual(row["options"], sorted(set(row["options"])))
        for task in TASKS.values():
            group = data["broader"]["rows"][task["id"]]
            entries = {k for row in group if row["matched"] for k in row["pair"]}
            self.assertEqual(task["sources"].keys(), entries)
