"""Check the frozen negative results and the independent Requests comparison."""

import gzip
import json
import unittest

from bench.check_guards import RECORD, check


class GuardEvidence(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(gzip.decompress(RECORD.read_bytes()))

    def test_recount_every_method_and_every_reference_case(self):
        result = check(self.data)
        self.assertEqual(len(result), 18)
        self.assertEqual(
            [(row["method"], row["expanded"]) for row in result if row["accepted"]],
            [("adaptive", True), ("single-source", True)],
        )
        self.assertEqual(
            [(row["attempts"], row["evaluations"]) for row in result[:2]], [(1, 26), (12, 33)]
        )
        self.assertEqual(sum(not r["accepted"] for r in result[:16]), 15)
        grid = self.data["study"]["grid"]
        wide = self.data["study"]["methods"][-2]["solution"]
        self.assertEqual([len(row["different"]) for row in grid[wide]], [24, 24])
        cli = self.data["cli"]
        self.assertIsNone(cli["cost"]["total_agent_usd"])
        self.assertEqual(cli["cost"]["test_processes"], 28)
        self.assertEqual(len(cli["gate"]["inputs"]), 7)
        self.assertEqual(
            [r["checks"] for r in cli["gate"]["confirmations"]],
            [{"grid": True, "upstream": True}] * 2,
        )

    def test_an_omitted_failure_is_detected(self):
        self.data["study"]["methods"].pop(3)
        with self.assertRaisesRegex(ValueError, "competitor"):
            check(self.data)

    def test_a_stale_grid_or_changed_timing_is_detected(self):
        row = self.data["study"]["grid"]["reference"][1]
        row["values"][0][1] = "unexpected"
        with self.assertRaisesRegex(ValueError, "observations"):
            check(self.data)
        row["values"][0][1] = "0"
        self.data["study"]["methods"][0]["seconds"] = 0
        with self.assertRaisesRegex(ValueError, "public charge"):
            check(self.data)
