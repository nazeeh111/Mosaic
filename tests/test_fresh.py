"""Recount prospective decisions and independent outcomes, including failed searches."""

import unittest

from bench.verify_fresh import RESULTS, read_gz, validate_public, verify


class NewDjangoTests(unittest.TestCase):
    def test_search_and_grading(self):
        data = read_gz(RESULTS / "fresh-search.json.gz")
        grades = read_gz(RESULTS / "fresh-grades.json.gz")
        summaries = validate_public(data)
        self.assertEqual(sum(s["queries"] for s in summaries.values()), 238)
        self.assertEqual(sum(s["inputs"] for s in summaries.values()), 56)
        self.assertEqual(sum(s["unavailable"] for s in summaries.values()), 10)
        result = verify(data, grades)
        for c, record in result["cases"].items():
            self.assertEqual(record["input_passes"], 0)
            self.assertEqual(record["unavailable"], 0)
            self.assertEqual(len(record["outcomes"]), 10)
            self.assertFalse(any(r.get("skipped") for r in grades[c].values()))
        for label, r in result["totals"].items():
            self.assertEqual(
                r["new"], int(label in ("relative", "base", "random", "evolve", "additive"))
            )
            self.assertEqual(r["rejected"], 1)
            self.assertEqual(r["new"] + r["rejected"] + r["miss"] + r["uncertain"], 5)
            self.assertEqual(r["public"], 61 + r["proposals"])
            self.assertEqual(r["gate"], 61 + 2 * r["new"])
        task = data["14608"]["public"]
        winner = task["methods"]["relative"]["winner"]
        self.assertEqual(task["methods"]["base"]["winner"], winner)
        self.assertNotEqual(grades["14608"]["positive"]["tree"], winner)
        self.assertEqual(len(grades["14608"]["repeat-" + winner]["passed"]), 75)
        grades["14608"]["repeat-" + winner]["tree"] = task["base"]
        with self.assertRaisesRegex(ValueError, "different program"):
            verify(data, grades)

    def test_changing_an_unsuccessful_execution_changes_the_seal(self):
        data = read_gz(RESULTS / "fresh-search.json.gz")
        grades = read_gz(RESULTS / "fresh-grades.json.gz")
        row = data["15741"]["public"]
        row["methods"]["adaptive"]["planning"] += 1
        with self.assertRaisesRegex(ValueError, "changed decision"):
            verify(data, grades)
