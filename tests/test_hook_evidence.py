"""False positives, one-source transfers and ambiguous results must stay visible."""

import unittest
from copy import deepcopy

from bench.verify_hooks import OUTPUT, check, read_gz


class HookEvidence(unittest.TestCase):
    def setUp(self):
        self.data = read_gz(OUTPUT)

    def test_previous_failure_and_wider_archive(self):
        matches, gaps, lost, charges = check(self.data)
        self.assertEqual(charges["executions"], 17)
        self.assertEqual(matches["move-0"], {"tree": [], "syntax": []})
        self.assertEqual(len(matches["move-1"]["syntax"]), 1)
        self.assertEqual(gaps["move-0"], ["manual_api"])
        self.assertEqual(lost["move-0"], ["preexisting_stealth_flag"])
        self.assertEqual(lost["reference"], ["manual_api", "preexisting_stealth_flag"])

    def test_reject_credit_for_two_donors_or_unrecorded_work(self):
        for path, bad in [
            (("runs", "current", "result", "cross_run_required"), True),
            (("runs", "current", "result", "cost", "test_processes"), 5),
            (("runs", "previous", "result", "trace", 3, "passed"), 0),
            (("runs", "ordinary", "result", "trace", 1, "inherited", "position"), 2),
            (("runs", "current", "result", "trace", -1, "tree"), "another"),
            (("grade", "independent-move-0", "scenarios", "manual_api", "outcome"), "changed"),
            (("grade", "baselines", "moves", "move-0", "patch"), "changed"),
            (("grade", "repeat-upstream-move-0", "skipped"), ["missing"]),
        ]:
            with self.subTest(path=path):
                data = deepcopy(self.data)
                current = data
                for part in path[:-1]:
                    current = current[part]
                current[path[-1]] = bad
                with self.assertRaises(ValueError):
                    check(data)
