"""Selective test resolution, including partial records and their reuse."""

import json
import random
import unittest
from collections import Counter

from test_engine import Project, tree

from bench.cells import ARMS, assess, initial, larger, primary
from bench.evidence import read
from bench.verify_transfer import RESULTS
from mosaic.audit import audit
from mosaic.diagnosis import nearest, next_check, refine
from mosaic.edits import Space
from mosaic.engine import recover, solve
from mosaic.execution import evaluate


class Resolution(unittest.TestCase):
    def test_irreplaceable_witness_needs_every_outstanding_check(self):
        self.assertIsNone(next_check({0: 0, 1: 7}, {1: 6}, 1, "witness", list("abcd")))
        self.assertIsNone(next_check({0: 1, 1: 3}, {1: 2}, 1, "witness", list("abc")))

    def test_condition_on_measured_failures_and_query_only_conflict_members(self):
        # C fails on the base and on three competitors. B has not yet run
        # on those competitors. Unknown results supply no failure votes.
        rows = {0: 1, 1: 7, 2: 2, 4: 2, 8: 2}
        skipped = {1: 6, 2: 2, 4: 2, 8: 2}
        self.assertEqual(next_check(rows, skipped, 1, "witness", list("abcd")), "c")
        # Only A is missing from every lower row. C has a higher raw risk,
        # but cannot prove or disprove whether A ever passes.
        rows = {0: 14, 1: 5, 2: 1, 4: 1, 8: 1}
        skipped = {1: 5, 2: 1, 4: 1, 8: 1}
        self.assertEqual(refine(rows, skipped, list("abcd"), False)[1], (1, "core"))
        self.assertEqual(next_check(rows, skipped, 1, "core", list("abcd")), "a")

    def test_one_answer_at_a_time_against_the_complete_table(self):
        rng = random.Random(399)
        observed = set()
        for _ in range(500):
            n = rng.randrange(3, 10)
            names = list(range(n))
            target = (1 << n) - 1
            truth = {m: rng.randrange(target) for m in range(rng.randrange(3, 15))}
            skipped = {}
            for m, value in truth.items():
                other = rng.randrange(target)
                if m and other and other | value != target:
                    skipped[m] = other
            upper = {m: v | skipped.get(m, 0) for m, v in truth.items()}
            while True:
                result, q = refine(upper, skipped, names, True)
                if not q:
                    break
                m, reason = q
                observed.add(reason)
                index = next_check(upper, skipped, m, reason, names)
                ask = skipped[m] if index is None else 1 << index
                self.assertEqual(ask & skipped[m], ask)
                skipped[m] ^= ask
                if not skipped[m]:
                    del skipped[m]
                upper[m] = truth[m] | skipped.get(m, 0)
            self.assertEqual(result["witness"], nearest(truth))
            self.assertNotIn(result["witness"], skipped)
            core = sum(1 << i for i in result["incompatible"])
            self.assertTrue(all(core & ~p for p in upper.values()))
            for name, m in result["drop_witnesses"].items():
                self.assertFalse((core ^ (1 << name)) & ~(truth[m] & ~skipped.get(m, 0)))
            self.assertTrue(result["core_minimum_cardinality"])
            self.assertEqual(
                core.bit_count(),
                min(
                    i.bit_count()
                    for i in range(1, target + 1)
                    if all(i & ~v for v in truth.values())
                ),
            )
        self.assertEqual(observed, {"core", "witness"})

    def test_impossible_measurement_and_error(self):
        space = Space({"p": "0"}, [{"p": "1"}])

        def measure(tree, role):
            return {"passed": 1} if role == "base" else {"passed": 0, "unknown": 14}

        for bad in (
            {"passed": 0, "unknown": 14},
            {"passed": 0, "unknown": 0},
            {"passed": 4, "unknown": 12},
        ):
            with self.assertRaisesRegex(ValueError, "requested checks"):
                solve(space, list("abcd"), measure, budget=0, selective=lambda _, __, v=bad: v)
        report = solve(
            space, list("abcd"), measure, budget=0, selective=lambda _, __: {"passed": None}
        )
        self.assertEqual(report["status"], "inconclusive")
        self.assertFalse(report["exhaustive"])


class SelectiveWorkflow(Project):
    def test_unneeded_check_stays_unknown_and_intermediate_evidence_is_bound(self):
        checks = {
            "early": ["{python}", "-c", "from code_under_test import f; raise SystemExit(f()[0])"],
            **{k: ["{python}", "-c", f"raise SystemExit(1) # {k}"] for k in "xyz"},
        }
        log = self.create(
            self.root / "selective",
            {
                "version": 1,
                "paths": ["code_under_test.py"],
                "goal": "recover",
                "checks": checks,
                "defer": list("xyz"),
                "timeout": 120,
            },
        )
        log.record("failed", "terminal", tree(1))
        report, folder = recover(log, budget=0)
        self.assertEqual(report["diagnosis"], "selective-v3")
        self.assertEqual(report["cost"]["test_processes"], 15)
        self.assertEqual(report["cost"]["resumed_commands"], 2)
        self.assertEqual(report["cost"]["deferred_commands"], 3)
        self.assertEqual(report["status"], "exhausted")
        self.assertEqual(report["residual"]["incompatible"], ["x"])
        partial, first, last = report["trace"][1:]
        self.assertEqual([first["decision"]["check"], last["decision"]["check"]], ["x", "y"])
        self.assertEqual([r["unknown"] for r in (partial, first, last)], [14, 12, 8])
        self.assertTrue(audit(log, folder / "report.json")["decision_replay"])
        raw = log.evidence(last["tree"], report["fingerprint"], last)
        self.assertEqual(raw["extends"]["evidence"], first["evidence"])
        self.assertEqual([c["check"] for c in raw["commands"]], ["y"])
        cached, out = recover(log, budget=0, reuse=True)
        self.assertEqual(cached["cost"]["resumed_commands"], 0)
        self.assertEqual(cached["residual"], report["residual"])
        self.assertTrue(audit(log, out / "report.json")["consistent"])
        with self.assertRaisesRegex(ValueError, "deferred checks"):
            evaluate(log.ws, tree(1), focus="x")
        with self.assertRaisesRegex(ValueError, "already measured"):
            evaluate(log.ws, tree(1), focus="x", observed=last["checks"])
        forged = {**raw, "focus": "z"}
        seq = log.measure(tree(1), report["fingerprint"], forged)
        with self.assertRaisesRegex(ValueError, "incomplete extension"):
            log.previous(last["tree"], report["fingerprint"])
        with log.db:
            log.db.execute(
                "UPDATE evidence SET record=? WHERE seq=?", (json.dumps({}), first["evidence"])
            )
        with self.assertRaisesRegex(ValueError, "record bytes"):
            log.evidence(last["tree"], report["fingerprint"], last)
        with self.assertRaisesRegex(ValueError, "record bytes"):
            audit(log, out / "report.json")
        self.assertGreater(seq, last["evidence"])


class HistoricalTables(unittest.TestCase):
    def test_replay_counts_and_independent_minimum_checks(self):
        recorded = read(RESULTS / "cells.json")
        omissions = {}
        for panel, stream in (("issues", primary()), ("larger", larger(omissions))):
            reproduced = assess(stream)
            frozen = recorded[panel]
            self.assertEqual(reproduced["orders"], frozen["orders"])
            self.assertEqual(reproduced["first_losses"], frozen["first_losses"])
            for case, counts in reproduced["cases"].items():
                for label, value in counts.items():
                    if not label.endswith(("_seconds", "_cpu")):
                        self.assertEqual(frozen["cases"][case][label], value)
        self.assertEqual(omissions, recorded["larger"]["exclusions"])
        for panel, size in (("issues", 3300), ("controlled", 8640), ("larger", 10)):
            report = recorded[panel]
            total = report["totals"]
            self.assertEqual(total["runs"], size)
            self.assertEqual(total["misses"] + total["solves"], size)
            for key, value in total.items():
                self.assertAlmostEqual(value, sum(row[key] for row in report["cases"].values()))
            for arm in ARMS:
                self.assertEqual(total[arm + "_total"], total["initial"] + total[arm + "_extra"])
                self.assertGreaterEqual(total[arm + "_extra"], total["lower"])
                self.assertEqual(total[arm + "_nonminimum"], 0)
                self.assertEqual(total[arm + "_unproven"], 0)
            self.assertEqual(total["frequency_equal"], size)

    def test_batching_obligatory_measurements_preserves_real_issue_totals(self):
        # Run the production scheduling rule, which sometimes chooses a
        # whole row. The study implements one command per step independently.
        costs = Counter()
        for case, _, table, n, splits in primary():
            names = list(range(n))
            for early in splits:
                rows, unknown = initial(table, n, early)
                costs[case] += n * len(rows) - sum(x.bit_count() for x in unknown.values())
                if (1 << n) - 1 in table.values():
                    continue
                while True:
                    task, request = refine(rows, unknown, names, False)
                    if not request:
                        self.assertEqual(task["witness"], nearest(table))
                        break
                    mask, reason = request
                    index = next_check(rows, unknown, mask, reason, names)
                    ask = unknown[mask] if index is None else 1 << index
                    self.assertEqual(ask & unknown[mask], ask)
                    costs[case] += ask.bit_count()
                    rows[mask] &= ~ask | table[mask]
                    unknown[mask] ^= ask
                    if not unknown[mask]:
                        del unknown[mask]
        frozen = read(RESULTS / "cells.json")["issues"]["cases"]
        self.assertEqual(dict(costs), {case: c["targeted_total"] for case, c in frozen.items()})
