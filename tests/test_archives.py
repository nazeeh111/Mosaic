import json
import unittest
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[1] / "bench" / "results"


def read(name):
    return json.loads((RESULTS / f"{name}.json").read_bytes())


class ArchiveChecks(unittest.TestCase):
    def test_cross_language_receipts(self):
        screen = read("multilingual")
        self.assertEqual(len(screen["cases"]), 56)
        self.assertEqual(sum(len(r.get("states", ())) > 1 for r in screen["cases"].values()), 10)
        self.assertEqual(
            sum(
                len(set(r["states"]) - {r["terminal"]})
                for r in screen["cases"].values()
                if "states" in r
            ),
            17,
        )
        cases = read("cross-language")
        self.assertEqual(len({r["case"] for r in cases}), 4)
        for r in cases:
            episode = screen["cases"][r["case"]]
            self.assertEqual(set(episode["states"]), set(r["states"]))
            self.assertEqual(episode["calls"], r["calls"])
            self.assertEqual(episode["reported_usd"], r["reported_usd"])
            self.assertEqual(r["recovery_model_calls"], 0)
            if r["status"] != "scored":
                self.assertEqual(r["case"], "jekyll__jekyll-9141")
                self.assertEqual(r["status"], "reference_outside_fixture")
                continue
            universe = r["universe"]
            self.assertEqual(len(universe), len(r["states"]) + episode["extra_trees"] + 1)
            self.assertFalse(universe[r["base"]]["gate"])
            for name, m in r["methods"].items():
                initial = {r["base"], r["terminal"]}
                if name != "terminal":
                    initial.update(r["states"])
                self.assertTrue(initial <= set(m["trace"]) <= universe.keys())
                self.assertEqual(len(m["trace"]), m["probe"]["queries"])
                self.assertEqual(len(set(m["trace"]) - initial), m["attempts"])
                self.assertLessEqual(m["attempts"], 12)
                key = m["answer"]
                if key:
                    self.assertIn(key, m["trace"])
                    self.assertEqual(universe[key]["public"], r["target"])
                self.assertEqual(m["accepted"], bool(key and universe[key]["gate"]))
                self.assertEqual(m["accepted"], m["confirmation_s"] > 0)

    def test_junit_agrees_on_same_artifact(self):
        reference = read("junit")
        results = reference["versions"]
        (case,) = [r for r in read("cross-language") if r["case"] == reference["instance"]]
        self.assertEqual(case["terminal"], results["terminal"]["tree"])
        self.assertEqual(case["base"], results["base"]["tree"])
        self.assertEqual(case["reference"], results["upstream"]["tree"])
        for row in results.values():
            self.assertEqual(row["tests"], 26)
        for key in ("earlier", "earlier_repeat"):
            self.assertEqual(results[key]["tree"], case["methods"]["adaptive"]["answer"])
            self.assertEqual(results[key]["failed"], [])
        self.assertEqual(results["upstream"]["failed"], [])
        for key in ("base", "terminal"):
            self.assertEqual(results[key]["failed"], ["testEqualsIntegerAndBigInteger"])
