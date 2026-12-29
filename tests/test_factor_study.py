"""Source-free checks of the exhaustive inventory, failed searches and second gate."""

import unittest
from copy import deepcopy

from bench.factor_recovery import replay
from bench.verify_factor_grades import GRADES
from bench.verify_factor_grades import verify as grade
from bench.verify_factors import PUBLIC, verify
from bench.verify_fresh import read_gz


class WholeFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read_gz(PUBLIC)
        cls.grades = read_gz(GRADES)

    def test_inventory_and_changed_contract(self):
        checked = verify(self.data)
        self.assertEqual(
            sum(q["costs"]["inventory"]["all"]["calls"] for q in checked.values()), 458
        )
        self.assertEqual(checked["14248"]["mismatch"]["answers"], 36)
        self.assertEqual(checked["19783"]["swapped_dependency"]["false_negative"], 15)
        self.assertEqual(
            sum(q["costs"]["pool+inventory"]["verify"]["calls"] for q in checked.values()), 69
        )
        self.assertEqual(
            sum(q["false_positive"] + q["false_negative"] for q in checked.values()), 0
        )
        self.assertEqual(checked["19783"]["costs"]["pool+first"]["short-01"]["calls"], 13)
        self.assertFalse(checked["14315"]["integrated"])
        self.assertFalse(checked["14248"]["integrated"])

    def test_partial_claims_versus_the_full_table(self):
        report = {c: replay(c, r) for c, r in self.data.items()}
        self.assertEqual(report["14315"]["scope_certificate"]["minimum_missing"]["count"], 1)
        self.assertEqual(report["19783"]["status"], "recovered")
        self.assertIsNone(report["19783"]["scope_certificate"])
        gap = report["14248"]
        self.assertEqual(gap["optimal_missing"], 3)
        self.assertEqual(gap["scope_certificate"]["conflict"]["checks"], ["str-product"])
        self.assertNotIn("minimum_missing", gap["scope_certificate"])

    def test_experiment_reaches_the_certified_minimum_on_a_real_grid(self):
        prior = replay("14248", self.data["14248"])
        new = replay("14248", self.data["14248"], method="separate")
        self.assertEqual(new["probes"], prior["probes"])
        self.assertEqual(new["scope_certificate"]["minimum_missing"]["count"], 3)
        self.assertEqual(new["optimal_missing"], len(new["missing"]))
        self.assertLess(len(new["missing"]), len(prior["missing"]))

    def test_upstream_and_additional_checks_are_different(self):
        r = grade(self.data["19783"], self.grades)
        self.assertEqual((r["upstream_passed_twice"], r["matching_reference_twice"]), (15, 10))
        self.assertEqual(list(r["disagreements"].values()), [31] * 5)

    def test_integrity(self):
        data = deepcopy(self.data)
        data["14248"]["rows"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete table"):
            verify(data)
        corrupt = deepcopy(self.grades)
        first = next(iter(corrupt["gates"]))
        corrupt["gates"][first]["executed"] = 5
        with self.assertRaisesRegex(ValueError, "upstream result changed"):
            grade(self.data["19783"], corrupt)
        corrupt = deepcopy(self.grades)
        corrupt["panel"][first]["calls"][0][2] = "0" * 64
        with self.assertRaisesRegex(
            ValueError, "unstable observation|historical comparison changed"
        ):
            grade(self.data["19783"], corrupt)
        corrupt = deepcopy(self.grades)
        del corrupt["panel"][first]
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            grade(self.data["19783"], corrupt)
