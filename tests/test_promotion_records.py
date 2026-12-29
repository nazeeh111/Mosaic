"""Verify both rankings separately from the additional finite-set observations."""

import unittest
from copy import deepcopy

from bench.verify_promotion import GRADE, PUBLIC, public, read_gz, validate_grades


class Nominations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read_gz(PUBLIC)
        cls.grades = read_gz(GRADE)

    def test_public_success_does_not_survive_evaluation(self):
        decisions = public(self.data)
        self.assertEqual(len(self.data["runs"]), 57)
        self.assertEqual(
            {k for k, v in decisions.items() if v["winner"]}, {"joint", "single-dispatch", "greedy"}
        )
        panels, charges = validate_grades(self.data, self.grades)
        self.assertEqual(charges["executions"], 17)
        for name in ("joint", "single-dispatch", "greedy"):
            key = decisions[name]["winner"]
            for which in ("first-", "repeat-"):
                self.assertFalse(self.grades["upstream-" + which + key]["passed"])
                self.assertEqual(panels[which + key]["disagree"], 103 if name == "greedy" else 36)
        self.assertEqual(panels["reference"]["disagree"], 36)
        self.assertEqual(panels["base"]["disagree"], 18)

    def test_reject_hidden_crash_or_missing_confirmation(self):
        key = self.data["plan"]["proposals"]["joint"]
        for tag in ("hide", "skip", "alter"):
            records = deepcopy(self.grades)
            if tag == "hide":
                records["upstream-first-" + key]["errors"] = []
            elif tag == "skip":
                del records["upstream-repeat-" + key]
            else:
                records["panel-first-" + key]["answers"]["cases"][0]["expected"] = "equal"
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                validate_grades(self.data, records)
