"""Offline coverage of the transfer comparison and the complete tables on misses."""

import contextlib
import io
import unittest
from copy import deepcopy

from bench.record_misses import OUT, SEAL, review
from bench.verify_records import FROZEN, GRADE, PUBLIC, VERIFIED, read_gz, recount, sha


class Records(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public = read_gz(PUBLIC)
        cls.grade = read_gz(GRADE)
        cls.misses = read_gz(OUT)

    def test_separate_control_and_terminal_histories(self):
        self.assertEqual(sha(self.public), FROZEN)
        self.assertEqual(sha(self.grade), VERIFIED)
        self.assertEqual(sha(self.misses), SEAL)
        summary = recount(self.public, self.grade)
        self.assertEqual(summary["totals"]["eligible"], 80)
        wins = summary["results"]
        self.assertEqual([wins[m]["wins"] for m in ("record", "pass", "tips")], [61, 16, 11])
        self.assertEqual(wins["record"]["exact"], 61)
        self.assertEqual(wins["record"]["multi"], 15)
        self.assertEqual(wins["distance"]["losses"] + wins["distance"]["gains"], 0)
        with contextlib.redirect_stdout(io.StringIO()):
            tally = review(self.public, self.misses)
        self.assertEqual((tally["cases"], tally["programs"], tally["reachable"]), (19, 7264, 9))

    def test_reject_changed_nominations_and_missing_measurements(self):
        public = deepcopy(self.public)
        row = next(
            row for row in public["rows"].values() if row["arms"]["record"]["status"] == "recovered"
        )
        row["arms"]["record"]["chosen"] = row["source"]
        with self.assertRaisesRegex(ValueError, "winner"):
            recount(public)
        grade = deepcopy(self.grade)
        entry = next(iter(grade["rows"].values()))
        chosen = next(e for e in entry["checks"].values() if len(e["checks"]) == 2)
        chosen["checks"].pop()
        with self.assertRaisesRegex(ValueError, "confirmation"):
            recount(self.public, grade)
        misses = deepcopy(self.misses)
        next(iter(misses["rows"].values()))["answers"].pop()
        with (
            self.assertRaisesRegex(ValueError, "incomplete"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            review(self.public, misses)
