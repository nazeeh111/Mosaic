"""Cross-check the proof against all completions on small tables and independent records."""

import itertools
import json
import unittest
from collections import Counter

from bench.certificate_study import RULES, measure, primary
from bench.verify_transfer import RESULTS
from mosaic.diagnosis import diagnose, refine
from mosaic.edits import Space
from mosaic.engine import solve


class Certificates(unittest.TestCase):
    def test_choose_an_alternate_core_without_supposing_any_skipped_pass(self):
        # The base passes only c. The input fails b and c and has not run a.
        # The first possible explanation is a. The single known conflict b
        # is already enough. Resolving a could never change the best tree.
        rows = {0: 4, 1: 1}
        for label in ("original", "compact"):
            self.assertEqual(
                refine(rows, {1: 1}, list("abc"), False, **RULES[label]),
                (None, (1, "core")),
            )
        report, query = refine(rows, {1: 1}, list("abc"), False)
        self.assertIsNone(query)
        self.assertEqual(report["witness"], 0)
        self.assertEqual(report["incompatible"], ["b"])
        self.assertEqual(report["missing"], ["a", "b"])
        self.assertTrue(report["core_minimum_cardinality"])
        self.assertEqual(report["drop_witnesses"], {"b": 0})
        self.assertEqual(report["scope"], "observed")

    def test_executable_decisions_and_legacy_replay(self):
        space = Space({"a": "0"}, [{"a": "1"}])

        def measure(tree, role):
            if role == "input":
                return {"passed": 0, "unknown": 1}
            return {"passed": 4 if tree["a"] == "0" else 1}

        prior = solve(space, list("abc"), measure, budget=0, paired_bounds=False)
        now = solve(space, list("abc"), measure, budget=0)
        self.assertEqual([r["role"] for r in prior["trace"]], ["base", "input", "resolve"])
        self.assertEqual([r["role"] for r in now["trace"]], ["base", "input"])
        self.assertEqual(prior["residual"], now["residual"])
        self.assertEqual(now["status"], "exhausted")

    def test_incomplete_frontier_and_symmetric_failures(self):
        # There are 18**3 minimal triples, but only three failure profiles.
        names = list(range(54))
        failed = [(2**18 - 1) << (18 * i) for i in range(3)]
        values = {i: ((1 << 54) - 1) ^ f for i, f in enumerate(failed)}
        previous, _ = refine(values, {}, names, False, **RULES["original"])
        self.assertFalse(previous["core_minimum_cardinality"])
        revised = diagnose(values, names, False)
        self.assertTrue(revised["core_minimum_cardinality"])
        self.assertEqual(revised["incompatible"], [0, 18, 36])
        self.assertEqual(revised["drop_witnesses"], {0: 0, 18: 1, 36: 2})

    def test_any_completion_proves_the_same_claims(self):
        # Exhaust every 3-check lower/upper pair with a recorded failure, for
        # two incomplete inputs and every failing base. No random sampling.
        options = [(a, b) for a in range(7) for b in range(7) if a | b == b]
        stats = Counter()
        for base, (a, u), (b, v) in itertools.product(range(7), options, options):
            upper = {0: base, 1: u, 2: v}
            unknown = {i: mask for i, mask in ((1, a ^ u), (2, b ^ v)) if mask}
            report, query = refine(upper, unknown, list(range(3)), False)
            _, old = refine(upper, unknown, list(range(3)), False, **RULES["original"])
            if query:
                self.assertEqual(query, old)
                self.assertIn(query[0], unknown)
                stats[query[1]] += 1
                continue
            stats["shortcut"] += bool(old)
            w = report["witness"]
            core = sum(1 << i for i in report["incompatible"])
            self.assertTrue(report["core_minimum_cardinality"])
            self.assertNotIn(w, unknown)
            for i, m in report["drop_witnesses"].items():
                must = core ^ (1 << i)
                self.assertEqual(must & (upper[m] & ~unknown.get(m, 0)), must)
            for x, y in itertools.product(range(7), repeat=2):
                if not (a | x == x and x | u == u and b | y == y and y | v == v):
                    continue
                actual = {0: base, 1: x, 2: y}
                stats["completion"] += 1
                self.assertTrue(all(core & ~r for r in actual.values()))
                self.assertEqual(w, min(actual, key=lambda m: (-actual[m].bit_count(), m)))
                for smaller in range(1, 8):
                    if smaller.bit_count() < core.bit_count():
                        self.assertTrue(any(not smaller & ~r for r in actual.values()))
        for key in ("witness", "core", "shortcut", "completion"):
            self.assertGreater(stats[key], 0)

    def test_replay_every_public_split(self):
        published = json.loads((RESULTS / "certificates.json").read_text())
        reproduced = measure(primary())
        expected = published["issues"]
        self.assertEqual(expected["decisions"], reproduced["decisions"])
        for name, counts in reproduced["totals"].items():
            for key, value in counts.items():
                if not key.endswith(("_cpu", "_wall")):
                    self.assertEqual(value, expected["totals"][name][key], (name, key))
        for section in ("issues", "complete", "partial"):
            total = published[section]["totals"]["all"]
            self.assertEqual(total["solves"] + total["misses"], total["runs"])
            for key, count in total.items():
                if not key.endswith(("_cpu", "_wall")):
                    self.assertEqual(
                        count, sum(c[key] for c in published[section]["by_case"].values())
                    )
            self.assertEqual(total["both_unproved"], 0)
            self.assertEqual(total["both_suboptimal"], 0)
            self.assertEqual(total["more"], 0)
            self.assertEqual(total["compact_commands"], total["original_commands"])
            self.assertEqual(total["runs"], total["equal"] + total["fewer"])

    def test_live_commands_charge_actual_work_and_preserve_measured_witnesses(self):
        data = json.loads((RESULTS / "certificate-live.json").read_text())
        expected = {"1142": (28, 26), "5414": (34, 32), "14248": (91, 79)}
        self.check_runs(data, expected, ["original", "both", "both", "original"])

    def test_selective_live_costs_and_exact_residuals(self):
        data = json.loads((RESULTS / "cells-live.json").read_text())
        expected = {"1142": (26, 26), "5414": (32, 32), "14248": (79, 69)}
        self.check_runs(data, expected, ["row", "targeted", "targeted", "row"])
        for case in data.values():
            for row in case["trials"]:
                self.assertEqual(row["residual"], case["trials"][0]["residual"])
                self.assertGreaterEqual(row["recover"]["seconds"], row["cost"]["test_wall_seconds"])
                self.assertGreater(row["audit"]["seconds"], 0)

    def check_runs(self, data, expected, order):
        self.assertEqual(set(data), set(expected))
        originals = {}
        for name in ("production", "transfer"):
            for line in (RESULTS / (name + ".jsonl")).read_bytes().splitlines():
                r = json.loads(line)
                originals[r["instance"].split("-")[-1]] = r
        for case, record in data.items():
            archived = originals[case]
            keys = {
                archived["base"],
                *(v["tree"] for v in archived["pool"].values() if "tree" in v),
            }
            measured = {p["tree"]: p["bits"] for p in archived["probes"] if p["tree"] in keys}
            self.assertEqual(set(measured), keys)
            self.assertEqual(record["table"], measured)
            names = record["names"]
            full = (1 << len(names)) - 1
            a, b = expected[case]
            self.assertEqual([r["arm"] for r in record["trials"]], order)
            self.assertEqual(len({r["witness"] for r in record["trials"]}), 1)
            for cost, row in zip((a, b, b, a), record["trials"], strict=True):
                self.assertEqual(row["cost"]["test_processes"], cost)
                self.assertEqual(row["cost"]["recovery_model_calls"], 0)
                self.assertIsNone(row["cost"]["total_agent_usd"])
                self.assertEqual({r[1] for r in row["rows"]}, keys)
                charged = 0
                earlier = {}
                for role, tree, score, unknown in row["rows"]:
                    self.assertEqual(score, measured[tree] & ~unknown)
                    if role == "resolve":
                        self.assertFalse(unknown & ~earlier[tree])
                        self.assertNotEqual(earlier[tree], unknown)
                        charged += (earlier[tree] ^ unknown).bit_count()
                    else:
                        charged += len(names) - unknown.bit_count()
                    earlier[tree] = unknown
                self.assertEqual(charged, cost)
                for _, tree, score, unknown in row["rows"][-2:]:
                    self.assertEqual(tree, row["witness"])
                    self.assertEqual(
                        score.bit_count(), max(r.bit_count() for r in measured.values())
                    )
                    self.assertEqual(unknown, 0)
                residual = row["residual"]
                core = sum(1 << names.index(key) for key in residual["incompatible"])
                self.assertTrue(all(core & ~r for r in measured.values()))
                self.assertTrue(residual["core_minimum_cardinality"])
                self.assertEqual(
                    core.bit_count(),
                    min(
                        mask.bit_count()
                        for mask in range(1, full + 1)
                        if all(mask & ~v for v in measured.values())
                    ),
                )
