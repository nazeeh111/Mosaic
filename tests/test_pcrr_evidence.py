"""Check the published paired comparison without loading any external code."""

import copy
import unittest

from bench.evidence import ROOT, read, sha
from bench.pcrr_controls import public
from bench.pcrr_gate import FROZEN, SEAL
from bench.pcrr_report import tally
from bench.pcrr_run import classify


class PairedEvidence(unittest.TestCase):
    def test_recount_all_reserves_and_rejections(self):
        report = read(ROOT / "results/pcrr/grades.json")
        self.assertEqual(sha(FROZEN), SEAL)
        self.assertEqual(report["decisions"], SEAL)
        summary = tally(report["cases"])
        self.assertEqual(summary, report["summary"])
        self.assertEqual(summary["control_mismatches"], [])
        self.assertEqual(summary["disk_controls"]["calls"], 43)
        for method, r in summary["methods"].items():
            with self.subTest(method=method):
                self.assertEqual(len(r["states"] + r["misses"] + r["rejected"]), 28)
                self.assertEqual(len(set(r["states"] + r["misses"] + r["rejected"])), 28)
                self.assertEqual(r["accepted"], r["by_budget"]["8"])

    def test_omitted_repeat_or_control_has_no_credit(self):
        original = read(ROOT / "results/pcrr/grades.json")["cases"]
        item = next(a for a in FROZEN["assignments"] if a["methods"]["cuts"]["answer"])
        values = copy.deepcopy(original)
        values[item["case"]][item["methods"]["cuts"]["answer"]].pop()
        with self.assertRaisesRegex(ValueError, "missing repeat"):
            tally(values)
        broken = copy.deepcopy(original)
        broken[item["case"]][item["donor"]][0]["verdicts"] = "0" * 64
        verdict = tally(broken)
        self.assertIn(item["donor"], verdict["control_mismatches"])
        self.assertEqual(verdict["methods"]["cuts"]["accepted"], 8)

    def test_select_entire_labels_and_never_leak_stable_labels(self):
        labels = {"a": "new", "b": "old", "c": "old", "d": "reserve"}

        def row(fail):
            return {
                "labels": labels,
                "skipped": [],
                "passed": {n: n != fail for n in labels},
                "failed": [fail],
            }

        controls = row("a"), row("b")
        c = classify({"target": ["new"], "prior": ["old", "reserve"]}, *controls)
        req, mapping, expected = public({"names": ["old", "reserve", "new"]}, c, *controls)
        self.assertEqual(req["names"], ["old", "new"])
        self.assertEqual(set(mapping), {"a", "b", "c"})
        self.assertTrue(all("d" not in v for v in expected))

    def test_no_prior_tests_cannot_prove_a_regression(self):
        base = {"labels": {"a": "new"}, "skipped": [], "passed": {"a": False}}
        trial = {**base, "passed": {"a": True}}
        result = classify({"target": ["new"], "prior": []}, base, trial)
        self.assertEqual(result["status"], "no_regression_tests")
