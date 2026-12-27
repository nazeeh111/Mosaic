"""Partial checks may guide search but may never stand in for a pass."""

import itertools
import json
import random
import unittest

from test_engine import SPEC, Project, tree

from mosaic.audit import audit
from mosaic.control import certify, resume_point
from mosaic.diagnosis import diagnose, nearest, refine
from mosaic.edits import Space
from mosaic.engine import recover, solve, verify
from mosaic.workspace import validate_spec


class BoundTests(unittest.TestCase):
    def test_unknown_pass_cannot_bypass_expensive_test(self):
        space = Space({"f": "old"}, [{"f": "new"}])
        with self.assertRaisesRegex(ValueError, "known failure"):
            solve(space, ["a", "b"], lambda t, r: {"passed": 1, "unknown": 0 if r == "base" else 2})

    def test_sparse_solutions_and_cores_against_brute_force(self):
        rng = random.Random(261223)
        reasons = {"witness": 0, "core": 0}
        for _ in range(500):
            n = rng.randrange(2, 9)
            names = [f"q{i}" for i in range(n)]
            target = (1 << n) - 1
            actual = {m: rng.randrange(target) for m in range(rng.randrange(2, 23))}
            optimistic = actual.copy()
            deferred = {}
            for m, passed in actual.items():
                if m and (skips := rng.randrange(target) & ~passed) and passed | skips != target:
                    deferred[m] = skips
                    optimistic[m] |= skips
            while True:
                report, query = refine(optimistic, deferred, names, True)
                if query is None:
                    break
                m, why = query
                reasons[why] += 1
                self.assertIsNotNone(deferred.pop(m))
                optimistic[m] = actual[m]
            self.assertEqual(report["witness"], nearest(actual))
            self.assertNotIn(report["witness"], deferred)
            core = sum(1 << names.index(k) for k in report["incompatible"])
            self.assertTrue(all(v & core != core for v in optimistic.values()))
            for name, mask in report["drop_witnesses"].items():
                needed = core ^ (1 << names.index(name))
                self.assertEqual(actual[mask] & ~deferred.get(mask, 0) & needed, needed)
            minimum = min(
                mask.bit_count()
                for mask in range(1, target + 1)
                if all(v & mask != mask for v in actual.values())
            )
            self.assertTrue(report["core_minimum_cardinality"])
            self.assertEqual(len(report["incompatible"]), minimum)
            self.assertEqual(report["missing"], diagnose(actual, names, True)["missing"])
        self.assertTrue(min(reasons.values()) > 0)

    def test_exhaustion_resolves_only_possible_counterexamples(self):
        # Bit zero can pass alone. In the second row, check one might
        # pass, so a sound two-element conflict requires measuring it.
        s = Space({"x": "0"}, [{"x": "1"}])
        observations = []

        def read(t, role):
            observations.append(role)
            if role == "base":
                return {"passed": 1}
            if role == "resolve":
                return {"passed": 2}
            return {"passed": 0, "unknown": 2}

        result = solve(s, ["a", "b"], read, budget=0)
        self.assertEqual(observations, ["base", "input", "resolve"])
        self.assertEqual(result["trace"][-1]["decision"], {"reason": "core"})
        self.assertEqual(result["residual"]["incompatible"], ["a", "b"])
        self.assertEqual(result["status"], "exhausted")
        self.assertEqual(result["attempts"], 0)

    def test_failed_resolution_removes_exhaustion(self):
        s = Space({"x": "0"}, [{"x": "1"}])

        def read(t, role):
            if role == "resolve":
                return {"passed": None}
            return {"passed": 0, "unknown": 2 if role == "input" else 0}

        result = solve(s, ["a", "b"], read, budget=0)
        self.assertFalse(result["exhaustive"])
        self.assertEqual(result["status"], "inconclusive")
        self.assertEqual(result["residual"]["scope"], "observed")


class DeferredTests(Project):
    def fixture(self):
        marker = self.root / "count"
        code = (
            f"from pathlib import Path; Path({str(marker)!r}).open('a').write('1');"
            "from code_under_test import f; raise SystemExit(int(f()[0]==3))"
        )
        spec = {**SPEC, "checks": {"costly": ["{python}", "-c", code]}, "defer": ["costly"]}
        return self.create(self.root / "deferred", spec), marker

    def test_positive_requires_every_check_and_fresh_gate(self):
        from test_control import GATE

        log, calls = self.fixture()
        log.record("a", "failed", tree(1))
        log.record("b", "failed", tree(0, 2))
        out, folder = recover(log, budget=1)
        self.assertEqual(out["status"], "recovered")
        self.assertEqual(calls.read_text(), "1111")
        self.assertEqual(out["cost"]["deferred_commands"], 2)
        self.assertEqual(out["cost"]["resolutions"], 0)
        for item in out["trace"]:
            if item["role"] == "input":
                self.assertEqual(item["unknown"], 8)
                self.assertNotIn("costly", item["checks"])
        self.assertTrue(audit(log, folder / "report.json")["consistent"])
        self.assertTrue(certify(log, folder / "report.json", GATE)["new_over_failed_pool"])
        self.assertTrue(verify(log, tree(1))["runs"][0]["checks"]["costly"])
        retry, redo = recover(log, budget=2, reuse=True)
        self.assertEqual(retry["tree"], out["tree"])
        self.assertTrue(audit(log, redo / "report.json")["consistent"])

    def test_witness_needs_full_evidence_before_handoff(self):
        log, calls = self.fixture()
        log.record("one", "failed", tree(1))
        report, folder = recover(log, budget=0)
        self.assertEqual(report["cost"]["resolutions"], 1)
        self.assertEqual(report["cost"]["test_processes"], 8)
        last = report["trace"][-1]
        raw = log.evidence(last["tree"], report["fingerprint"], last)
        self.assertEqual(raw["extends"]["evidence"], report["trace"][1]["evidence"])
        self.assertEqual([r["check"] for r in raw["commands"]], ["costly"])
        self.assertEqual(report["residual"]["missing"], ["y"])
        self.assertEqual(report["status"], "exhausted")
        self.assertEqual(calls.read_text(), "1111")
        card = json.loads((folder / "next.json").read_text())
        self.assertEqual(card["evidence"][-1], str(report["trace"][-1]["evidence"]))
        self.assertEqual(resume_point(log, folder / "next.json")[0], tree(1))
        self.assertTrue(audit(log, folder / "report.json")["decision_replay"])
        log.record("second", "failed", tree(0, 2))
        new, path = recover(log, budget=1, reuse=True)
        self.assertTrue(audit(log, path / "report.json")["consistent"])
        self.assertTrue(new["new_over_failed_pool"])

    def test_contract_rejects_missing_or_duplicate_commands(self):
        for bad in ["x", ["y"], [True], ["z", "z"], {}]:
            with self.assertRaisesRegex(ValueError, "defer"):
                validate_spec({**SPEC, "defer": bad})

    def test_apparent_pass_forces_expensive_failure(self):
        spec = {
            "version": 1,
            "paths": SPEC["paths"],
            "goal": "only the exact value",
            "checks": {
                "basic": ["{python}", "-c", "from code_under_test import f; assert f()[0]==1"],
                "suite": ["{python}", "-c", "from code_under_test import f; assert f()[1]==2"],
            },
            "defer": ["suite"],
        }
        log = self.create(self.root / "gate", spec)
        for i, (x, y) in enumerate(itertools.product((0, 1), (0, 2))):
            if (x, y) not in ((0, 0), (1, 2)):
                log.record(str(i), "end", tree(x, y))
        result, path = recover(log, budget=4)
        self.assertEqual(result["status"], "recovered")
        self.assertTrue(result["new_over_failed_pool"])
        self.assertEqual(result["trace"][-1]["checks"], {"basic": True, "suite": True})
        self.assertTrue(audit(log, path / "report.json")["consistent"])
