import gzip
import json
import unittest

from bench.verify_experience import PUBLISHED, sha, totals, verify


class StudyReceiptTests(unittest.TestCase):
    def test_stream_and_reported_comparisons(self):
        rows = list(map(json.loads, gzip.decompress(PUBLISHED.read_bytes()).splitlines()))
        verify(rows, run=False)
        self.assertEqual(len({d["source"] for d in rows}), 167)
        self.assertEqual(sum(not d["passing"] for d in rows), 172)
        for arm, solved, attempts in [
            ("adaptive", 90, 976),
            ("majority", 99, 1059),
            ("experience", 101, 905),
        ]:
            result = totals(rows, arm)
            self.assertEqual((result["new"], result["proposals"]), (solved, attempts))
            self.assertEqual(result["exact_new"], solved)
        self.assertEqual((result["wins"], result["losses"]), (18, 7))
        # Even a self-consistently rehashed report cannot import a future observation.
        first = rows[0]
        first["prior"].append(rows[-1]["source"])
        first["record"] = sha({k: v for k, v in first.items() if k != "record"})
        with self.assertRaisesRegex(ValueError, "future"):
            verify(rows, run=False)
