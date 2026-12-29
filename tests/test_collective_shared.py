import unittest
from collections import Counter
from unittest.mock import patch

from bench.collective import METHODS, episode, unit
from bench.collective_pack import compact
from bench.collective_shared import Measurements, check, shared, untimed
from bench.evidence import sha


class SharedPool(unittest.TestCase):
    def test_separate_tasks_and_fresh_witness(self):
        calls = []

        def execute(text):
            calls.append(text)
            return [len(text), 0, False]

        book = Measurements(execute)
        for _ in range(5):
            self.assertEqual(book("a"), [1, 0, False])
        book("b")
        self.assertEqual(calls, ["a", "b"])
        self.assertEqual(
            book.confirm({"b"}, execute),
            {
                "requested": 6,
                "evaluated": 2,
                "confirmed": 1,
                "rechecks": sha({sha(unit("b")): [1, 0, False]}),
            },
        )
        self.assertEqual(calls, ["a", "b", "b"])
        with self.assertRaisesRegex(ValueError, "changed witness"):
            book.confirm({"a"}, lambda text: [0, 0, False])
        Measurements(execute)("a")
        self.assertEqual(calls[-1], "a")

    def test_distinct_requests_and_fresh_replay_across_methods(self):
        case = {
            "n": 7,
            "fn": "f",
            "args": ["value"],
            "public": [None] * 3,
            "variants": {
                "def f(value):\n    return value\n": ["chatgpt"],
                "def f(value):\n    if value < 0:\n        return 0\n    return 1\n": ["gpt-4"],
            },
        }
        calls = Counter()
        repeat = Counter()

        def result(text):
            return [1 if "return value" in text else 2, 0, False]

        def measure(text):
            calls[text] += 1
            return result(text)

        def confirm(text):
            repeat[text] += 1
            return result(text)

        actual = shared(case, measure, confirm)
        self.assertGreater(actual["requested"], actual["evaluated"] + actual["confirmed"])
        self.assertEqual((actual["evaluated"], actual["confirmed"]), (len(calls), len(repeat)))
        self.assertTrue(set(repeat) <= set(calls))
        self.assertEqual(set(calls.values()) | set(repeat.values()), {1})
        cold = compact({m: episode(case, m, result)[0] for m in METHODS})
        self.assertEqual(untimed(cold), actual["replay"])
        public = {"cases": [cold]}
        records = {
            "public": sha(public),
            "cases": [actual],
            "setup": {"wall": 1, "cpu": 1},
            "run": {"wall": 1, "cpu": 1},
            "total": {"wall": 2, "cpu": 2},
        }
        # The global roster check requires all real tasks. Exercise the
        # additional checks here on a small independent cold experiment.
        with patch("bench.collective_shared.verify"):
            self.assertEqual(check(public, records)["evaluated"], len(calls))
            for edit in ({"id": 7.0}, {"confirmed": 0}, {"rechecks": "0" * 64}):
                with self.subTest(edit=edit), self.assertRaises(ValueError):
                    check(public, {**records, "cases": [{**actual, **edit}]})
            records["run"]["cpu"] = 0
            with self.assertRaisesRegex(ValueError, "empty run clock"):
                check(public, records)

    def test_timing_only_is_excluded(self):
        row = {"plans": {"a": [[[1], 1, "observed", None, 0.4]]}}
        before = untimed(row)
        row["plans"]["a"][0][-1] = 0.8
        self.assertEqual(untimed(row), before)
        row["plans"]["a"][0][1] = 0
        self.assertNotEqual(untimed(row), before)
