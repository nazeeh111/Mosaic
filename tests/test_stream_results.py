"""Exercise the public replay without loading or running third-party code."""

import copy
import unittest

from bench.verify_stream import RECORD, compare, read_gz, verify


class RecordedStream(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read_gz(RECORD)

    def test_complete_gap(self):
        missing = verify(self.data)
        self.assertFalse(missing[None])
        self.assertEqual(missing[5], ["prefix-hole"])
        self.assertEqual(missing[7], ["before-first"])
        for m in range(8):
            self.assertTrue(missing[m])
            self.assertTrue(set(missing[m]) & {"prefix-hole", "before-first"})

    def test_witness_or_charge_cannot_be_edited(self):
        for key in ("witness", "charge", "drop", "absent"):
            with self.subTest(key=key):
                obj = copy.deepcopy(self.data)
                if key == "charge":
                    obj["verified"]["methods"]["adaptive"]["search"]["wall"] = 0
                elif key == "witness":
                    obj["confirmation"]["witness-7"]["shrunk"][1] = [None, 1]
                elif key == "drop":
                    obj["task"]["diagnosis"]["residual"]["drop_witnesses"]["before-first"] = 5
                else:
                    obj["task"]["diagnosis"]["trace"].pop()
                with self.assertRaises(ValueError):
                    verify(obj)

    def test_reconstruct_delivery_order(self):
        grid = copy.deepcopy(self.data["primary"]["reference"][0]["grid"])
        self.assertFalse(compare(grid, grid))
        grid[0][-1] = []
        with self.assertRaises(ValueError):
            compare(grid, grid)
