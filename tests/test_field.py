import contextlib
import copy
import gzip
import io
import json
import unittest

from bench.verify_field import RECEIPT, verify


class FieldEvidence(unittest.TestCase):
    def test_installed_results_are_complete(self):
        records = json.loads(gzip.decompress(RECEIPT.read_bytes()))
        with contextlib.redirect_stdout(io.StringIO()):
            result = verify(records)
        self.assertEqual(
            {m: c["solved"] for m, c in result.items()},
            {"distance": 2, "additive": 1, "adaptive": 1},
        )
        self.assertEqual(sum(c["miss"] for c in result.values()), 5)
        self.assertEqual(sum(c["public"] for c in result.values()), 204)
        self.assertEqual(sum(c["additional"] for c in result.values()), 72)

    def test_reject_incomplete_cost_gate_or_worker_evidence(self):
        records = json.loads(gzip.decompress(RECEIPT.read_bytes()))
        for change in (
            lambda result: result["costs"].pop("audit"),
            lambda result: result["acceptance"]["inputs"].pop(),
            lambda result: result["acceptance"]["confirmations"][1]["checks"].update(
                upstream=False
            ),
            lambda result: result.update(minimum_runs=1),
            lambda result: result.update(usd=None),
            lambda result: result["history"].reverse(),
        ):
            modified = copy.deepcopy(records)
            change(modified["batches"]["runs"]["distance"])
            with (
                self.subTest(change=change),
                self.assertRaises(ValueError),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                verify(modified)
