"""Verify the published follow-ups without importing the search or the tested framework."""

import unittest
from collections import Counter, defaultdict

from bench.verify_transfer import RESULTS, convert, digest, rows, trial, verify


def read(name):
    import json

    return json.loads((RESULTS / f"{name}.json").read_bytes())


class PartialStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {
            item["case"]: convert(item, encode=False) for item in rows(RESULTS / "partial.jsonl")
        }

    def test_each_assignment_is_charged_with_unknowns_and_failures(self):
        totals = verify(RESULTS / "partial.jsonl", partial=True)
        self.assertEqual(len(self.data), 12)
        self.assertEqual(sum(r["calls"] for r in self.data.values()), 711)
        self.assertEqual(
            {k for k, r in self.data.items() if r["status"] == "unscored"}, {"13212", "11477"}
        )
        self.assertEqual(
            sum(len(r.get("result", {}).get("inputs", [])) for r in self.data.values()), 110
        )
        self.assertEqual(len(totals), 7)
        self.assertEqual(sum(t["novel"] for t in totals.values()), 1)
        self.assertEqual(totals["pool/adaptive"]["novel"], 1)
        self.assertEqual(totals["pool/adaptive"]["extra"], 73)
        self.assertEqual(totals["pool/transfer"]["extra"], 3)
        self.assertEqual(totals["pool/transfer"]["profiling"], 120)
        self.assertEqual({v["tasks"] for v in totals.values()}, {10})
        self.assertFalse(self.data["16263"]["result"]["pool"]["adaptive"]["all_failed"])
        extra = rows(RESULTS / "partial-rechecks.jsonl")
        self.assertEqual([x["status"] for x in extra], ["unscored", "scored", "scored"])
        costs = defaultdict(Counter)
        for c in extra[1:]:
            convert(c, encode=False)
            r = c.pop("result")
            c["status"] = "ready"
            trial(r, c, costs, partial=True)
        self.assertEqual(sum(x["answers"] for x in costs.values()), 0)
        self.assertEqual({v["tasks"] for v in costs.values()}, {2})

    def test_independent_sqlite_results_distinguish_merged_filter_from_reference(self):
        c = self.data["14140"]
        r = c["result"]
        t = read("conditions")
        self.assertEqual(digest(r), t["trial"])
        self.assertEqual(len(c["full"]), 205)
        self.assertEqual(len(t["direct"]), 48)
        self.assertEqual(len(t["methods"]), 5)
        self.assertEqual(len(r["inputs"]), 8)
        for key in r["inputs"]:
            self.assertEqual(sum(r["evidence"]["gate-" + key]["passed"].values()), 203)
        runs = t["runs"]
        self.assertEqual(runs["recovered"]["tree"], r["pool"]["adaptive"]["answer"])
        self.assertEqual(runs["recovered"]["observations"], runs["repeat"]["observations"])
        self.assertEqual(len(runs["recovered"]["differences"]), 40)
        self.assertEqual(len(runs["submitted"]["differences"]), 40)
        self.assertEqual(len(runs["base"]["differences"]), 100)
        for name in ("reference", "reference-repeat"):
            self.assertFalse(runs[name]["differences"])
        for name, v in runs.items():
            outcomes = {}
            for k, direct in t["direct"].items():
                outputs = {m: v["differences"].get(k + "/" + m, direct) for m in t["methods"]}
                outcomes[k] = {
                    "direct": direct,
                    "canonical": k not in v["shapes"],
                    "results": outputs,
                }
            self.assertEqual(digest(outcomes), v["observations"], name)

    def test_analogy_decisions_are_separate_from_primary(self):
        trials = rows(RESULTS / "analogy.jsonl")
        self.assertEqual(len(trials), 12)
        successes = Counter()
        for v in trials:
            if v["status"] == "unscored":
                self.assertEqual(self.data[v["case"]]["status"], "unscored")
                continue
            plan = v["plan"]
            source = self.data[plan["case"]]["result"]
            self.assertEqual(plan["trial"], digest(source))
            self.assertEqual(v["recovery_model_calls"], 0)
            for name, method in v["methods"].items():
                trace = method["trace"]
                self.assertEqual(trace, [i["tree"] for i in plan["options"][name]][: len(trace)])
                self.assertLessEqual(len(trace), 4)
                self.assertTrue(set(trace).isdisjoint([source["base"], *source["inputs"]]))
                decisions = [v["evidence"]["probe-" + t]["passed"] for t in trace]
                green = [
                    k for k, row in zip(trace, decisions, strict=True) if row and all(row.values())
                ]
                self.assertEqual(green, [method["answer"]["tree"]] if method["answer"] else [])
                if method["novel"]:
                    answer = method["answer"]["tree"]
                    self.assertTrue(source["pool"]["adaptive"]["all_failed"])
                    self.assertTrue(
                        all(
                            all(v["evidence"][stage + "-" + answer]["passed"].values())
                            for stage in ("gate", "repeat")
                        )
                    )
                    self.assertEqual(read("query-cli")["answer"], answer)
                    self.assertEqual(read("query-projection")["selection"], method["answer"])
                    successes[name, plan["case"]] += 1
        self.assertEqual(successes, {("profiled", "13406"): 1})

    def test_profile_savings_match_actual_processes(self):
        live = read("lazy-live")
        trials = live["trials"]
        self.assertEqual(
            [t["policy"] for t in trials], ["eager", "on-demand", "on-demand", "eager"]
        )
        self.assertEqual([len(t["calls"]) for t in trials], [35, 28, 28, 35])
        self.assertEqual(len({t["trace"] for t in trials}), 1)
        for t in trials:
            self.assertEqual(t["outcome"], trials[0]["outcome"])
            self.assertIsNone(t["outcome"]["winner"])
            self.assertEqual(t["pin"], digest([live["pin"], t["policy"]]))
            self.assertAlmostEqual(t["child_cpu"], sum(c["cpu"] for c in t["calls"]))
            self.assertLessEqual(t["invocation_seconds"], t["search_wall"])
        report = read("lazy-partial")
        self.assertEqual(len(report["rows"]), 12)
        for row in report["rows"]:
            if row["status"] == "compared":
                result = self.data[row["case"]]["result"]
                self.assertEqual(row["trial"], digest(result))
                self.assertLessEqual(set(row["full"]["versions"]), set(row["eager"]["versions"]))
        for stage, expected in [("eager", 12), ("first", 7), ("full", 7)]:
            self.assertEqual(
                sum(len(v[stage]["versions"]) for v in report["rows"] if stage in v), expected
            )
