"""The timing comparison must pair identical programs in all six orders."""

import unittest

from bench.verify_planning import RESULT, read_gz, report


class Timings(unittest.TestCase):
    def test_orders_and_inputs(self):
        record = read_gz(RESULT)
        result = report(record)
        self.assertEqual(result["inputs"], 110)
        self.assertEqual(len(result["build"]), 16)
        self.assertEqual(result["plan"].keys(), {"shared", "batch"})
        trials = record["trials"]["batch"]["trials"]
        trials[0] = trials[1]
        with self.assertRaisesRegex(ValueError, "order"):
            report(record)
