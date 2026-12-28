"""Source-free consistency checks for archive coverage and paired retries."""

import gzip
import json
import unittest
from pathlib import Path

from bench.recurrence import collect

RESULTS = Path(__file__).parents[1] / "bench" / "results"
DATA = json.loads((RESULTS / "interfaces.json").read_bytes())


class InterfaceRecords(unittest.TestCase):
    def test_original_pool_prices_and_repeated_decisions(self):
        cases = DATA["cases"]
        self.assertEqual(len(DATA["screen"]), 20)
        self.assertEqual(sum(d["inputs"] for d in DATA["screen"].values()), 174)
        self.assertEqual({c for c, d in DATA["screen"].items() if d["sites"]}, set(cases))
        for case, n, checks in [("15103", 7, 4), ("15809", 8, 2)]:
            r = cases[case]
            initial = {*r["inputs"].values(), r["base"]}
            self.assertEqual(len(initial), n + 1)
            self.assertTrue(all(not r["gates"][k]["passed"] for k in initial))
            self.assertEqual(r["recovery_calls"], 0)
            self.assertIsNone(r["original_usd"])
            self.assertIsNone(r["original_seconds"])
            for name, decision in r["decisions"].items():
                probes = [r["probes"][i] for i in decision["probes"]]
                keys = {q["tree"] for q in probes}
                self.assertEqual(len(probes), len(keys))
                if name != "delete-expanded":
                    self.assertTrue(initial <= keys)
                    self.assertEqual(len(keys - initial), decision["attempts"])
                self.assertLessEqual(decision["attempts"], 12)
                grades = [r["gates"][k] for k in initial]
                if decision["solution"]:
                    key = decision["solution"]
                    self.assertIn(key, keys - initial)
                    win = r["gates"][key]
                    for gate in (win, win["repeat"]):
                        grades.append(gate)
                        self.assertEqual(
                            (gate["executed"], gate["skipped"], gate["passed"]), (checks, 0, True)
                        )
                    trials = r["wider"]["results"][key]
                    self.assertEqual([g["seed"] for g in trials], [0, 7])
                    self.assertEqual(
                        [g["differences"] for g in trials], [72, 72] if case == "15103" else [0, 0]
                    )
                    self.assertEqual(decision["wide"], case == "15809")
                self.assertEqual(decision["grade_calls"], len(grades))
                self.assertAlmostEqual(
                    sum(g["cpu"] for g in grades + probes), decision["audited_cpu"]
                )
                self.assertAlmostEqual(sum(g["seconds"] for g in grades), decision["audit_seconds"])
            first = r["decisions"]["adaptive-expanded"]
            self.assertEqual(first["first_hit"], 1)
            self.assertEqual(first["solution"], DATA["screen"][case]["first"])
            cli = r["cli"]["results"]
            self.assertEqual(cli[0]["tree"], first["solution"])
            self.assertEqual(
                [s["gate"]["status"] for s in cli],
                ["rejected", "passed"] if case == "15103" else ["passed"],
            )
            for item in cli:
                self.assertFalse(item["cross_run_required"])
                self.assertTrue(item["audit"]["decision_replay"])
                self.assertTrue(all(not q["passed"] for q in item["gate"]["inputs"]))
                self.assertEqual(len(item["gate"]["confirmations"]), 2)
                self.assertEqual(item["cost"]["recovery_model_calls"], 0)
            self.assertTrue(cli[-1]["gate"]["new_over_failed_pool"])
        self.assertEqual(cases["15809"]["cli"]["results"][0]["donors"], {})
        self.assertEqual(cases["15103"]["cli"]["results"][1]["cost"]["inherited_rejections"], 8)

    def test_matched_new_contract(self):
        retry = DATA["retry"]
        self.assertEqual([c["matches"] for c in retry["controls"]], [280, 140, 196])
        self.assertEqual(len(retry["methods"]), 14)
        self.assertEqual(set(retry["gates"]), {"adaptive-expanded", "additive-expanded"})
        for name, row in retry["methods"].items():
            self.assertEqual(row["cost"]["recovery_model_calls"], 0)
            self.assertEqual(
                row["attempts"],
                sum(
                    not cached and role in {"search", "reduce"}
                    for _, role, _, _, cached in row["trials"]
                ),
            )
            self.assertLessEqual(row["attempts"], 12)
            self.assertFalse(
                any(
                    (v & unknown) or (unknown and (v | unknown) == 127)
                    for _, _, v, unknown, _ in row["trials"]
                )
            )
            for metric in ("wall", "cpu"):
                self.assertAlmostEqual(
                    row["total"][metric],
                    sum(row[k][metric] for k in ("extension", "search", "audit_and_handoff"))
                    + retry["gates"].get(name, {}).get(metric, 0),
                )
            if name in retry["gates"]:
                receipt = retry["gates"][name]["receipt"]
                self.assertEqual(row["first"], 4 if name == "adaptive-expanded" else 7)
                self.assertTrue(receipt["new_over_failed_pool"])
                self.assertEqual(receipt["report"], row["report"])
                self.assertEqual(len(receipt["inputs"]), 7)
                self.assertTrue(all(not q["passed"] for q in [receipt["base"], *receipt["inputs"]]))
                self.assertEqual(
                    [q["tree"] for q in receipt["confirmations"] if q["passed"]], [row["tree"]] * 2
                )
            else:
                self.assertEqual(row["residual"]["missing"], ["filter", "template"])
                self.assertEqual(row["residual"]["scope"], "observed")

    def test_static_comparisons(self):
        full = map(json.loads, (RESULTS / "interface-bounds.jsonl").read_bytes().splitlines())
        for case, r in zip(["15103", "15809"], full, strict=True):
            self.assertTrue(r["instance"].endswith("-" + case))
            self.assertTrue(r["all_inputs_failed"] and r["positive"]["passed"])
            self.assertFalse(r["base"]["passed"])
            self.assertEqual(len(r["extra"]), 3 if case == "15103" else 8)
            self.assertFalse(any(v["passed"] for v in r["extra"].values()))
            self.assertEqual(
                set(r["extra"]), {k for m in r["methods"].values() for k in m["proposals"]}
            )
            self.assertEqual(
                r["methods"]["git"]["ordered_pairs"], r["distinct"] * (r["distinct"] - 1)
            )

    def test_recurrence_filter(self):
        diff = "diff --git a/p.py b/p.py\n--- a/p.py\n+++ b/p.py\n@@ -1,2 +1,2 @@\n-def f(x):\n-    raise ValueError()\n+def f(x=None):\n+    return x\n"
        pairs, whole, defaults, raises = collect(diff)
        self.assertEqual((len(whole), len(defaults), len(raises)), (2, 1, 1))
        self.assertTrue(defaults <= pairs)
        with self.assertRaises(ValueError):
            collect(diff.replace("p.py", "test_p.py"))
        data = json.loads(gzip.decompress((RESULTS / "recurrence.json.gz").read_bytes()))
        for key, count, overlap in [("reported", 1483, 7), ("wider", 4985, 15)]:
            group = data[key]
            self.assertEqual(len(group["rows"]), 500)
            self.assertEqual(group["counts"]["eligible"], count)
            self.assertEqual(sum(group["counts"].values()), 15000)
            self.assertEqual(sum(bool(v["token"][2]) for v in group["rows"].values()), overlap)
            self.assertEqual(group["rows"]["django__django-15103"]["default"], 1)
            self.assertGreater(group["rows"]["sympy__sympy-15809"]["raise"], 0)
