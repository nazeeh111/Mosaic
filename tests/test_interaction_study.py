"""Run the independent recount and make sure changes to both stages matter."""

import unittest
from copy import deepcopy

from bench import verify_interactions as study


class Comparison(unittest.TestCase):
    def test_first_failing_component_trace_replay(self):
        from bench import trace_study as traces

        data = study.read_gz(traces.OUT)
        self.assertEqual(study.sha(data), traces.SEAL)
        results = traces.review(data)
        for name, wins, calls in (
            ("full", 36, 308),
            ("short", 36, 318),
            ("base-only", 12, 408),
            ("blind", 0, 600),
        ):
            self.assertEqual((results[name]["accepted"], results[name]["runs"]), (wins, calls))
        trial = data["triples-400008"]["short"]
        self.assertTrue(trial["winner"])
        profile = next(e for e in trial["events"] if e[1] == "profile")
        profile[0] = "f" * 64
        with self.assertRaisesRegex(ValueError, "profile"):
            traces.review(data)

    def test_cumulative_charges_and_counterexamples(self):
        public = study.read_gz(study.SEARCH)
        grade = study.read_gz(study.GRADE)
        self.assertEqual(study.sha(public), study.CHOICES)
        self.assertEqual(study.sha(grade), study.HELD)
        results = study.totals(public, grade)
        for arm, successes in {
            "rescue": 35,
            "earlier": 12,
            "no-sharing": 24,
            "pairs-only": 24,
            "mapped": 36,
            "random-rows": 33,
        }.items():
            v = results["overall"][arm]
            self.assertEqual(v["accepted"], successes)
            self.assertEqual(v["trials"], 40)
            self.assertEqual(v["passing_inputs"], 0)
            self.assertGreater(v["total_seconds"], v["seconds"])
            self.assertGreater(v["total_cpu"], v["cpu"])
        self.assertEqual(results["overall"]["rescue"]["programs"], 903)
        row = deepcopy(public["rows"]["pairs-399001"])
        case = deepcopy(grade["rows"]["pairs-399001"])
        winner = row["arms"]["rescue"]["winner"]
        nominees = study.public_trial("pairs", row)
        case["results"][winner]["tests"][1][0] ^= 1
        with self.assertRaisesRegex(ValueError, "unconfirmed"):
            study.grade_trial(row, nominees, case)
        case["results"][winner]["tests"][0][0] ^= 1
        self.assertNotIn(winner, study.grade_trial(row, nominees, case)[1])
        row["programs"][winner]["checks"][0] ^= 1
        with self.assertRaisesRegex(ValueError, "public grade"):
            study.public_trial("pairs", row)
