"""Check recorded observations against evidence, including minority outcomes."""

import copy
import unittest

from bench.verify_relations import GRADES, SEARCH, extra, read_gz, sha, verify


class RelationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grades = read_gz(GRADES)

    def test_exposed_tie_and_new_disagreement(self):
        scores, tables, _ = verify(read_gz(SEARCH), self.grades)
        self.assertEqual(scores["local"], scores["boolean"])
        self.assertEqual(tables["local"]["panel"], {"agree": 2376})
        self.assertEqual(tables["local"]["file"], {"pass": 96, "XFail": 4})
        self.assertEqual(tables["local"]["extra"], {"correct": 631, "unknown": 51})
        self.assertEqual(tables["local"]["extra"], tables["single"]["extra"])
        self.assertEqual(tables["boolean"]["extra"]["wrong"], 4)
        self.assertEqual(tables["reference"]["extra"]["wrong"], 92)
        pairs = self.grades["trials"]
        losses = [
            r
            for r, q in zip(
                pairs["extra-reference-1"]["answers"]["probes"],
                pairs["extra-local-1"]["answers"]["probes"],
                strict=True,
            )
            if r["status"] == "correct" and q["status"] == "unknown"
        ]
        self.assertEqual(len(losses), 6)

    def test_reject_a_relabelled_or_duplicated_observation(self):
        for field in ("expected", "status", "duplicate"):
            row = copy.deepcopy(self.grades["trials"]["extra-local-1"])
            items = row["answers"]["probes"]
            if field == "duplicate":
                items[0] = items[1]
            elif field == "expected":
                items[0]["expected"] = not items[0]["expected"]
            else:
                items[0]["status"] = "wrong"
            row["digest"] = sha(row["answers"])
            with self.subTest(field=field), self.assertRaises(ValueError):
                extra(row)
