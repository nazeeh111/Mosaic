"""The observed failure certificate and the finite edit-space certificate differ."""

import unittest

from bench.learned_order_residual import (
    PUBLIC,
    conflict,
    limits,
    observed,
    pools,
    published,
    validate,
)


class ResidualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public = published("public")
        cls.result = published("residual")
        cls.jobs = {tag: (job, table) for tag, job, table in pools(cls.public, cls.result)}

    def test_observed_failure_is_not_a_proof_over_unseen_programs(self):
        counts = limits(self.public, self.result)
        self.assertEqual((counts["pools"], counts["public_pass"]), (62, 46))
        self.assertEqual((counts["singleton_before"], counts["singleton_resolved"]), (55, 40))
        self.assertEqual((counts["radius_1_solved"], counts["radius_2_solved"]), (41, 46))
        self.assertEqual((counts["no_public_pass"], counts["singleton_after"]), (16, 15))
        self.assertEqual(counts["public_winners"], 46)
        self.assertEqual(counts["programs"] - counts["known"], 17474)

    def test_joint_conflict_has_individual_examples(self):
        row, table = self.jobs["jellyfish/92807"]
        initial = conflict(observed(row), False)
        report = conflict(dict(enumerate(table)), True)
        self.assertEqual(len(initial["missing"]), 12)
        self.assertEqual(len(report["missing"]), 4)
        self.assertEqual(report["incompatible"], [1, 13])
        self.assertEqual([sum(bool(t & (1 << i)) for t in table) for i in (1, 13)], [32, 256])
        both = (1 << 1) | (1 << 13)
        self.assertFalse(any(t & both == both for t in table))
        self.assertEqual(len(report["preserve"]), 44)

    def test_incomplete_or_changed_table(self):
        row, table = self.jobs["jellyfish/92800"]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            validate(row, table[1:])
        with self.assertRaisesRegex(ValueError, "changed public"):
            validate(row, [table[0] ^ 1, *table[1:]])
        with self.assertRaisesRegex(ValueError, "invalid score"):
            validate(row, [PUBLIC + 1, *table[1:]])
