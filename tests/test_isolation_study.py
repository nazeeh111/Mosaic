"""Verify original and reserved labels independently of any generated functions."""

import copy
import unittest

from bench.verify_isolation import GRADE, PUBLIC, read_gz, verify, verify_row


class ModuleStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public = read_gz(PUBLIC)
        cls.grade = read_gz(GRADE)

    def test_totals_and_simple_baseline(self):
        result = verify(self.public, self.grade)
        total = result["totals"]["all"]
        self.assertEqual((total["tasks"], total["visits"], total["eligible"]), (36, 6000, 31))
        arms = result["methods"]["all"]
        self.assertEqual(arms["join"]["novel"], 14)
        self.assertEqual(arms["join"]["same_as_file"], 13)
        self.assertEqual(arms["file"]["novel"], 13)
        self.assertEqual(arms["adaptive"]["novel"], 2)

    def test_missing_grade_or_relabelled_nomination(self):
        task = "12-290001"
        row = copy.deepcopy(self.public["rows"][task])
        grade = copy.deepcopy(self.grade["rows"][task])
        chosen = row["decisions"]["join"]["winner"]
        slot = row["answers"][chosen]["files"][0]
        mask = grade["cache"][row["modules"][0]][slot]
        mask["mask"] ^= 1
        _, arms = verify_row(row, grade)
        self.assertEqual(arms["join"]["novel"], 0)
        row["answers"][chosen]["bits"] = 0
        with self.assertRaises(ValueError):
            verify_row(row, grade)
