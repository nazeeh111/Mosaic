"""The longer study must retain losses, split chronology and the reserved panel."""

import unittest
from copy import deepcopy

from bench import verify_locating as study


class LocateReceipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public = study.read_gz(study.PUBLIC)
        cls.grade = study.read_gz(study.GRADE)

    def test_budget_curves_and_losses(self):
        summary = study.verify(self.public, self.grade)
        for label, expected in (
            ("development", [0, 0, 1, 2, 6, 6]),
            ("fresh", [0, 0, 1, 3, 6, 8]),
        ):
            group = summary[label]
            arms = group["arms"]
            self.assertEqual([arms["automatic"][f"at_{b}"] for b in study.BUDGETS], expected)
            self.assertEqual(arms["automatic"]["misses"], 12 - expected[-1])
            self.assertEqual(arms["scoped"]["accepted"], expected[-1] + 1)
            self.assertEqual(arms["indexed"]["accepted"], expected[-1] + 1)
            self.assertEqual(arms["undivided"]["accepted"], expected[-1] - 4)
            self.assertEqual(arms["v1"]["misses"], 12)
            self.assertEqual(group["counts"]["rejected"], 0)

    def test_only_earlier_observations_justify_a_split(self):
        row = self.public["rows"]["fresh-384002"]
        for change in ("too_early", "repeat", "counts", "arm"):
            with self.subTest(change=change), self.assertRaises(ValueError):
                data = deepcopy(row)
                steps = data["arms"]["automatic"]["splits"]
                arm = "automatic"
                if change == "too_early":
                    steps[0][0] = 0
                elif change == "repeat":
                    steps.insert(0, steps[0])
                elif change == "counts":
                    steps[0][1:] = [9, 9]
                else:
                    arm = "undivided"
                    data["arms"][arm]["splits"] = steps
                study.splits(data, arm)

    def test_same_file_disagreement_invalidates_a_hypothesis(self):
        earlier = [{"files": ["a", "x"], "score": 0}, {"files": ["b", "y"], "score": 1}]
        probe = {"files": ["a", "y"]}
        self.assertTrue(study.compatible(earlier, probe, 2, 1))
        self.assertFalse(study.compatible(earlier, probe, 2, 2))
        earlier.append({**probe, "score": 0})
        self.assertFalse(study.compatible(earlier, probe, 2, 1))

    def test_official_grade_digest_covers_failure_diagnostics(self):
        g = deepcopy(self.grade)
        g["rows"]["fresh-384001"]["missing"] = []
        with self.assertRaisesRegex(ValueError, "different grade"):
            study.verify(self.public, g)
