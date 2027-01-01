"""Recheck every archived group, both controls, accounting and failure claims offline."""

import unittest
from copy import deepcopy

from bench import verify_lattice as original
from bench import verify_lattice_tail as more
from bench.lattice_holdouts import run
from bench.verify_lattice import load, sha


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = load(original.INPUTS)
        cls.public, cls.grade = load(original.PUBLIC), load(original.GRADE)
        cls.second, cls.repeat = load(more.PUBLIC), load(more.GRADE)

    def test_identity_and_all_frozen_actions(self):
        for f, signature in (original.PINS | more.PINS).items():
            self.assertEqual(sha(load(f)), signature)
        totals, groups = original.recount(self.inputs, self.public, self.grade)
        self.assertEqual(totals, {"tasks": 68, "inputs": 1078, "ordered": 733, "programs": 25})
        self.assertEqual(sum(c["eligible"] for c in groups.values()), 5436)
        self.assertEqual(sum(c["accepted"] for c in groups.values()), 13)
        self.assertEqual(sum(c["new_over_all"] for c in groups.values()), 0)
        self.assertEqual(sum(c["wrong"] for c in groups.values()), 76)
        counts, groups = more.recount(self.inputs, self.second, self.repeat)
        self.assertEqual(
            counts,
            {
                "groups": 955,
                "programs": 5522,
                "usable": 3218,
                "nominations": 82,
                "pair_first_programs": 19,
            },
        )
        for k, v in [
            ("eligible", 955),
            ("fit", 33),
            ("accepted", 18),
            ("rejected", 15),
            ("pair_accepted", 23),
            ("pair_first", 24),
            ("needs_trial_source", 24),
        ]:
            self.assertEqual(sum(c[k] for c in groups.values()), v, k)

    def test_each_held_back_worker(self):
        for tail, measures in ((None, [6131, 32, 1955, 30]), (self.second, [10838, 27, 363, 14])):
            result = run(self.inputs, self.public, tail)
            self.assertEqual(
                [
                    result[k]
                    for k in (
                        "tested",
                        "restored",
                        "accepted_by_short_witness_only",
                        "lost_by_requiring_equality",
                    )
                ],
                measures,
            )

    def test_refuse_a_changed_decision_and_a_changed_grade(self):
        case = self.second["rows"]["159"]
        pool = case["ids"].index(69)
        self.assertIsNone(case["result"]["plans"][pool]["pair"])
        damaged = deepcopy(self.second)
        entry = damaged["rows"]["159"]["result"]["plans"][pool]
        entry["lower"][1][1].pop()
        with self.assertRaisesRegex(ValueError, "incorrect bound"):
            more.recount(self.inputs, damaged)
        grade = deepcopy(self.repeat)
        repeat = grade["rows"]["159"]["answers"][1]
        repeat[next(iter(repeat))] ^= 1
        with self.assertRaisesRegex(ValueError, "judgments"):
            more.recount(self.inputs, self.second, grade)
        malformed = deepcopy(self.grade)
        malformed["rows"]["159"]["hidden"] += 1
        with self.assertRaisesRegex(ValueError, "test split"):
            original.recount(self.inputs, self.public, malformed)

    def test_obstruction_must_use_the_fewest_examples(self):
        usable = {0: [3, 1], 1: [0, 0]}
        with self.assertRaisesRegex(ValueError, "shorter"):
            original.review([1, 0], [0, 1], usable, [1, 1])
        with self.assertRaisesRegex(ValueError, "incorrect bound"):
            original.matches(
                ["0" * 64, [True, [[0], [1], [1]]]], (True, {frozenset([0]), frozenset([1])})
            )
