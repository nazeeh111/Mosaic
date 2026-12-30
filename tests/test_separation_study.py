"""Check charges, verdicts and missing grades without running the library functions."""

from __future__ import annotations

import unittest
from copy import deepcopy

from bench.verify_separation import GRADE, PUBLIC, read_gz, trial, verify


class TrialChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public = read_gz(PUBLIC)
        cls.grade = read_gz(GRADE)

    def test_reserved_totals(self):
        groups = verify(self.public, self.grade)
        self.assertEqual(groups["transfer-1"]["counts"]["eligible"], 11)
        self.assertEqual(groups["transfer-1"]["arms"]["automatic"]["accepted"], 7)
        self.assertEqual(groups["transfer-1"]["arms"]["indexed"]["accepted"], 8)
        self.assertEqual(groups["transfer-1"]["arms"]["dense-automatic"]["accepted"], 8)
        self.assertEqual(groups["transfer-1"]["arms"]["adaptive"]["accepted"], 4)
        self.assertEqual(groups["transfer-2"]["counts"]["nominations"], 0)
        self.assertEqual(groups["transfer-2"]["counts"]["unavailable_original"], 5)

    def test_tampered_answer_coverage_and_costs(self):
        key = next(
            k
            for k, v in self.public["rows"].items()
            if v["arms"].get("automatic", {}).get("winner")
        )
        original = self.public["rows"][key]
        grade = self.grade["rows"][key]
        key = original["arms"]["automatic"]["winner"]
        for change in ("grade", "assignment", "extra", "budget", "cost"):
            with self.subTest(change=change):
                row = deepcopy(original)
                g = deepcopy(grade)
                if change == "grade":
                    del g["checks"][key]
                elif change == "assignment":
                    row["programs"][key]["dense"] = 0
                elif change == "extra":
                    row["arms"]["automatic"]["trials"].append(key)
                elif change == "budget":
                    row["arms"]["automatic"]["trials"] = row["inputs"][:5]
                else:
                    row["arms"]["automatic"]["planning"]["cpu"] = -1
                with self.assertRaises(ValueError):
                    trial(row, g)

    def test_reserved_failure_is_a_rejection(self):
        key = next(
            k
            for k, v in self.public["rows"].items()
            if v["arms"].get("automatic", {}).get("winner")
        )
        row = self.public["rows"][key]
        grades = deepcopy(self.grade["rows"][key])
        grades["checks"][row["arms"]["automatic"]["winner"]]["answers"][0] ^= 1
        stats, counts = trial(row, grades)
        self.assertEqual(stats["automatic"]["accepted"], 0)
        self.assertEqual(stats["automatic"]["rejected"], 1)
        self.assertEqual(counts["rejected"], 1)
