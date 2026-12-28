"""A clock may stop the search. It cannot justify a stronger claim."""

import itertools
import json
from unittest.mock import patch

from test_engine import Project, tree

from mosaic.audit import audit, validated
from mosaic.engine import handoff, recover
from mosaic.workspace import digest


class DeadlineTests(Project):
    def rewrite(self, report, folder, space):
        # Keep the report ID, handoff and patch mutually consistent. Only
        # checking that these files agree would accept an unjustified claim.
        sibling = folder.parent / digest(report)[:20]
        sibling.mkdir()
        if report.get("residual"):
            (sibling / "next.json").write_text(json.dumps(handoff(self.log, report, space)))
            (sibling / "witness.patch").write_bytes((folder / "witness.patch").read_bytes())
        path = sibling / "report.json"
        path.write_text(json.dumps(report))
        return path

    def test_deadline_cannot_upgrade_a_partial_search_to_an_impossibility_proof(self):
        self.log.record("one", "end", tree(1))
        self.log.record("two", "end", tree(0, 2))
        result, folder = recover(self.log, budget=4, seconds=1e-8)
        self.assertEqual(result["status"], "time_limit")
        with patch("mosaic.execution.execute", side_effect=AssertionError("executed user code")):
            summary, _, space, _ = validated(self.log, folder / "report.json")
        self.assertEqual(result["residual"]["scope"], "observed")
        false_proof = {
            **result,
            "status": "exhausted",
            "exhaustive": True,
            "residual": {**result["residual"], "scope": "enumerated"},
        }
        with self.assertRaisesRegex(ValueError, "evidence mismatch"):
            audit(self.log, self.rewrite(false_proof, folder, space))
        self.assertTrue(summary["decision_replay"])
        self.assertEqual(result["deadline_poll"], 1)
        for changed in (None, 0, True, 2):
            with (
                self.subTest(changed=changed),
                self.assertRaisesRegex(ValueError, "evidence mismatch"),
            ):
                audit(self.log, self.rewrite({**result, "deadline_poll": changed}, folder, space))

    def test_legacy_timed_residual_must_be_justified_by_the_observed_table(self):
        self.log.record("one", "end", tree(1))
        self.log.record("two", "end", tree(0, 2))
        report, folder = recover(self.log, budget=4, seconds=1e-8)
        _, _, space, _ = validated(self.log, folder / "report.json")
        del report["deadline_poll"]
        summary = audit(self.log, self.rewrite(report, folder, space))
        self.assertFalse(summary["decision_replay"])
        task = report["residual"]
        for alteration in (
            {"scope": "enumerated"},
            {"core_minimum_cardinality": not task["core_minimum_cardinality"]},
            {"drop_witnesses": dict.fromkeys(task["incompatible"], 0)},
            {"preserve": []},
        ):
            changed = {**report, "residual": {**task, **alteration}}
            with self.subTest(alteration), self.assertRaisesRegex(ValueError, "evidence mismatch"):
                audit(self.log, self.rewrite(changed, folder, space))
        changed = {
            **report,
            "status": "exhausted",
            "exhaustive": True,
            "residual": {**task, "scope": "enumerated"},
        }
        with self.assertRaisesRegex(ValueError, "missing proof row"):
            audit(self.log, self.rewrite(changed, folder, space))

    def test_stop_after_one_query_replays_on_a_different_clock(self):
        self.log.record("one", "end", tree(8))
        self.log.record("two", "end", tree(0, 9))
        self.log.record("three", "end", tree(0, 0, 8))
        with patch("mosaic.engine.time") as clock:
            clock.monotonic.side_effect = itertools.count()
            report, folder = recover(self.log, budget=6, seconds=1.5)
        self.assertEqual(report["attempts"], 1)
        self.assertEqual(report["deadline_poll"], 2)
        self.assertEqual(report["status"], "time_limit")
        with patch("mosaic.engine.time") as clock:
            clock.monotonic.side_effect = [0, 10000]
            self.assertTrue(audit(self.log, folder / "report.json")["decision_replay"])

    def test_a_generous_deadline_preserves_full_replay(self):
        self.log.record("x", "end", tree(1))
        self.log.record("y", "end", tree(0, 2))
        report, folder = recover(self.log, budget=5, seconds=1e6)
        self.assertEqual(report["status"], "recovered")
        self.assertIsNone(report["deadline_poll"])
        self.assertTrue(audit(self.log, folder / "report.json")["decision_replay"])

    def test_time_limit_during_refinement_cannot_export_a_guess(self):
        log = self.create(
            self.root / "partial",
            {
                "version": 1,
                "paths": ["code_under_test.py"],
                "goal": "preserve a",
                "checks": {
                    "a": ["{python}", "-c", "from code_under_test import f; exit(f()[0])"],
                    **{k: ["{python}", "-c", f"exit(1) # {k}"] for k in "bc"},
                },
                "defer": ["b", "c"],
            },
        )
        log.record("x", "end", tree(1))
        report, folder = recover(log, budget=0, seconds=1e-8)
        self.assertEqual(report["status"], "inconclusive")
        self.assertIsNone(report["residual"])
        self.assertFalse((folder / "next.json").exists())
        self.assertTrue(audit(log, folder / "report.json")["decision_replay"])
