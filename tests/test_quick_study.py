"""Verify budget accounting and both renderings without evaluating any source."""

import unittest
from copy import deepcopy

from bench import verify_quick as q
from bench import verify_review as review


class QuickTrial(unittest.TestCase):
    def test_recount_and_failed_controls(self):
        public, grade = q.read_gz(q.PUBLIC), q.read_gz(q.GRADE)
        result = q.verify(public, grade)
        for name, solved, checks, full in [
            ("libraries", 8, 535, 2565),
            ("utilities", 5, 681, 3432),
        ]:
            group = result[name]
            arms = group["arms"]
            self.assertEqual(group["counts"]["identical"], 12)
            for arm in ("quick", "joined", "mapped", "full"):
                self.assertEqual(arms[arm]["accepted"], solved)
                self.assertEqual(arms[arm]["restored"], solved)
            self.assertEqual(arms["quick"]["paid"], checks)
            self.assertEqual(arms["quick"]["nonbase_inputs"], 0)
            self.assertEqual(arms["full"]["paid"], full)
            self.assertEqual(arms["flat"]["misses"], 12)
        key = "libraries-387003"
        row = public["rows"][key]
        g = deepcopy(grade["rows"][key])
        accepted = row["arms"]["quick"]["winner"]
        g["checks"][accepted]["answers"][0][1] ^= 1
        stats, _ = q.score(row, g)
        self.assertEqual(stats["quick"]["rejected"], 1)
        bad = deepcopy(row)
        bad["arms"]["quick"]["chain"].append(accepted)
        with self.assertRaises(ValueError):
            q.public_row("libraries", bad)

    def test_recount_of_the_corrected_review(self):
        data = review.read_gz(review.OUT)
        result = review.verify(data)
        self.assertEqual(result["passive"]["supported"], 0)
        self.assertEqual(result["static"]["supported"], 3)
        self.assertEqual(result["explore"]["supported"], 6)
        self.assertEqual(result["review"]["verified"], 6)
        data["corrected"]["rows"]["02-03"]["methods"]["explore"]["arguments"] = [1]
        with self.assertRaises(ValueError):
            review.verify(data)
