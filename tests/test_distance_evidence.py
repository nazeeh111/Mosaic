import gzip
import json
import unittest

from bench.verify_distance import FILE, teaching, verify
from bench.verify_experience import sha


class TransferRecords(unittest.TestCase):
    def test_history_and_unselected_outcomes(self):
        fit, rows = json.loads(gzip.decompress(FILE.read_bytes()))
        counts, by_method = verify(fit, rows)
        self.assertEqual(
            (counts["failed"], counts["distinct"], counts["programs"]), (184, 153, 9844)
        )
        self.assertEqual((by_method["distance"]["new"], by_method["distance"]["miss"]), (111, 73))
        self.assertEqual(by_method["learned"]["new"], 109)
        self.assertEqual(by_method["adaptive"]["new"], 113)
        self.assertTrue(
            all(
                not item["rejected"] and item["new"] == item["exact"] for item in by_method.values()
            )
        )

    def test_rehashing_a_training_vote_does_not_make_it_valid(self):
        fit, _ = json.loads(gzip.decompress(FILE.read_bytes()))
        row = next(r for r in fit["records"] if r[-1])
        row[-1][0][1][-1] ^= 1
        fit.pop("record")
        fit["record"] = sha(fit)
        with self.assertRaisesRegex(ValueError, "training votes"):
            teaching(fit, False)
