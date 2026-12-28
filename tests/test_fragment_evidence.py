import gzip
import json
import unittest

from bench.verify_fragments import FILE, SCREEN, inventory, read, verify


class FragmentEvidence(unittest.TestCase):
    def test_screen_and_both_scoring_scopes(self):
        screen = read(SCREEN)
        actual = inventory(screen)
        self.assertEqual(
            [actual[k] for k in ("episodes", "eligible", "events", "extra", "gains", "rejected")],
            [56, 13, 36, 12, 7, 1],
        )
        cases = json.loads(gzip.decompress(FILE.read_bytes()))
        totals = verify(cases, screen)
        for stats in totals.values():
            self.assertEqual(
                [stats[k] for k in ("new", "selected", "rejected", "miss")], [0, 1, 1, 2]
            )
            self.assertEqual(stats["calls"], 298)
            self.assertAlmostEqual(stats["reported_usd"], 6.1456, places=4)
        self.assertEqual(totals["selection"]["extra"], 0)
        self.assertEqual(totals["files"]["extra"], 7)
        self.assertEqual(totals["integrated"]["extra"], 16)

    def test_reject_changed_gate_and_missing_observations(self):
        cases = json.loads(gzip.decompress(FILE.read_bytes()))
        screen = read(SCREEN)
        row = cases["jekyll__jekyll-8771"]
        trial = next(iter(row["checks"].values()))[1]
        trial["output"] = row["reference"]["output"]
        with self.assertRaisesRegex(ValueError, "unstable"):
            verify(cases, screen)
        screen["jekyll__jekyll-8771"]["events"].pop()
        with self.assertRaisesRegex(ValueError, "missing files"):
            inventory(screen)
