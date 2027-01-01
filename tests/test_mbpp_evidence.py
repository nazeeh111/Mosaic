"""Every decision, negative result and repeated grade in the transfer screen."""

import unittest
from copy import deepcopy

from bench.verify_mbpp import GRADE, PUBLIC, SIZES, check_decisions, load, sha, verify


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public, cls.sizes, cls.grade = map(load, (PUBLIC, SIZES, GRADE))

    def test_independent_transfer_recount(self):
        self.assertEqual(
            sha(self.grade), "a132426bbeaabe1967c5d881e6f54baf7c16548f77e4c2978218a12c6632cbc7"
        )
        r = verify(self.public, self.sizes, self.grade)
        c = r["counts"]
        self.assertEqual((c["eligible"], c["pairs"], c["reserved"]), (63, 446, 9459))
        self.assertEqual((c["public_calls"], c["grade_calls"]), (2932, 712))
        self.assertEqual(c["eligible_no_passing_original"], 15)
        self.assertEqual(r["uncovered_inputs_per_pool"][0], 5)
        self.assertEqual(r["uncovered_inputs_per_pool"][1], 14)
        self.assertEqual(r["single_only_other_only_both"]["pool/one"], [0, 4, 1])
        self.assertEqual(r["methods"]["pool/again"]["opportunities"], 61)
        self.assertEqual(r["methods"]["pool/combined"]["accepted"], 3)
        self.assertEqual(r["methods"]["pairs/one"]["accepted"], 23)
        for result in r["methods"].values():
            self.assertEqual(result["no_passing_original"], 0)
            self.assertEqual(result["accepted"] + result["missed"], result["opportunities"])

    def test_no_silent_withdrawal_of_a_public_nomination(self):
        key, row = next(
            (key, r)
            for key, r in self.public["rows"].items()
            if r["info"]["pools"] and r["info"]["pools"][0]["actions"]["single"]
        )
        clone = deepcopy(row)
        clone["info"]["pools"][0]["actions"]["single"] = None
        with self.assertRaisesRegex(ValueError, "missing fit"):
            check_decisions(clone, self.sizes["rows"][key])

    def test_missing_or_disagreeing_repeats_are_errors(self):
        copy = deepcopy(self.grade)
        row = next(g for g in copy["rows"].values() if g["runs"])
        row["runs"][0].pop(next(iter(row["runs"][0])))
        with self.assertRaisesRegex(ValueError, "missing repeated grade"):
            verify(self.public, self.sizes, copy)
        row["runs"].pop()
        with self.assertRaisesRegex(ValueError, "grade budget"):
            verify(self.public, self.sizes, copy)
        with self.assertRaisesRegex(ValueError, "missing grade"):
            verify(self.public, self.sizes, {})
