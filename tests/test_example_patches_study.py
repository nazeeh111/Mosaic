"""Check the archived decisions without downloading code or executing recorded programs."""

import json
import unittest

from bench.example_patches import DATA, PINS, compare, greedy, load, oracle, score
from mosaic.workspace import digest


class ExampleStudy(unittest.TestCase):
    def test_greedy_can_miss_the_optimum(self):
        options = {"a": (15, 100, 0), "b": (19, 100, 0), "c": (44, 100, 0), "d": (19, 100, 1)}
        self.assertEqual(oracle(options, 200), ("b", "c"))
        for ratio in (False, True):
            self.assertEqual(-score(options, greedy(options, 200, ratio))[0], 5)

    def test_source_free_replay(self):
        recorded = json.loads(DATA.with_name("example-patches-receipts.json").read_bytes())
        self.assertEqual(digest(DATA.read_bytes()), recorded["packet_sha256"])
        tables = load()
        pairs = set()
        expected_live = set()
        for panel, count in (("archive", 2), ("field", 5), ("controlled", 1175)):
            cases = tables[panel]
            self.assertEqual(len(cases), count)
            actual = compare(cases)
            for key in ("totals", "budgets"):
                self.assertEqual(actual[key], recorded["panels"][panel][key])
            for name, case in cases.items():
                self.assertEqual(set(case), {"witness", "options", "current", "missing"})
                self.assertRegex(case["witness"], "^[a-f0-9]{64}$")
                for tree, (gain, size, lost, patch) in case["options"].items():
                    self.assertRegex(tree, "^[a-f0-9]{64}$")
                    self.assertRegex(patch, "^[a-f0-9]{64}$")
                    pairs.add((case["witness"], tree))
                if panel == "controlled" or not case["options"]:
                    continue
                expected_live.add(name)
                receipt = recorded["live"][name]
                options = {k: v[:3] for k, v in case["options"].items()}
                limit = sum(v[1] for v in options.values())
                selected = oracle(options, limit)
                self.assertEqual(receipt["report"], PINS[panel][name])
                self.assertEqual(receipt["witness"], case["witness"])
                self.assertEqual(receipt["limit"], limit)
                self.assertEqual(receipt["selected"], list(selected))
                self.assertEqual(
                    (-receipt["covered"], receipt["bytes"], receipt["lost"]),
                    score(options, selected)[:3],
                )
                self.assertEqual(receipt["fresh_rows"], 1 + len(selected))
                self.assertEqual(receipt["test_processes"], 1 + len(selected))
        self.assertEqual(set(recorded["live"]), expected_live)
        self.assertEqual(len(pairs), recorded["git"]["distinct_pairs"])
