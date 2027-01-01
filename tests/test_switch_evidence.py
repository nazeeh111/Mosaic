"""The published comparisons are chargeable even if all new answers are wrong."""

from copy import deepcopy
from unittest import TestCase

from bench.verify_switch import ARCHIVES, GRADE, SEARCH, load, sha, validate, verify


class SwitchEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = load(SEARCH)
        cls.g = load(GRADE)

    def test_public_choices_and_separate_grades(self):
        self.assertEqual(
            sha(self.s), "49cdc32c8e52b0806a2d3ef4f68236a989db593c01905747a3e9897f46650de9"
        )
        self.assertEqual(
            sha(self.g), "3f055a448bd2a5326e4ead9598d7b8c6984fe235d3dec55ee3d744cba307ba09"
        )
        report = verify(self.s, self.g)
        self.assertEqual(report["counts"]["groups"], 955)
        self.assertEqual(report["contrasts"]["single"], [0, 0, 106])
        self.assertEqual(report["contrasts"]["originals"], [30, 4, 76])
        self.assertEqual(report["contrasts"]["pair"], [101, 18, 5])
        self.assertEqual(report["counts"]["additional"], 29)
        self.assertEqual(report["methods"]["single"]["rejected"], 46)

    def test_installed_branch_decision(self):
        from bench.verify_switch_cli import NATIVE, SEAL, read, verify

        r = read(NATIVE)
        self.assertEqual(sha(r), SEAL)
        self.assertEqual(len(verify(r)["survivors"]), 2)
        r["decisions"][0]["proposal"]["yes"] = 4
        with self.assertRaisesRegex(ValueError, "decision"):
            verify(r)

    def test_changed_branch_and_unrepeated_grade(self):
        row = next(r for r in load(ARCHIVES[0])["cases"] if r["id"] == 100)
        data = deepcopy(self.s["rows"]["100"])
        grade = deepcopy(self.g["rows"]["100"])
        original = next(iter(data["plan"]["choices"].values()))["single"]
        original[2] = original[1]
        with self.assertRaisesRegex(ValueError, "different choice"):
            validate(row, data)
        grade["runs"].pop()
        with self.assertRaisesRegex(ValueError, "two repeats"):
            validate(row, self.s["rows"]["100"], grade)
