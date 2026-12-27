import json
from unittest.mock import patch

from test_engine import Project, tree

from mosaic.audit import audit
from mosaic.engine import recover


class AuditTests(Project):
    def test_offline_replay_and_detect_tampering(self):
        self.log.record("x", "end", tree(1, 0, 8))
        self.log.record("y", "end", tree(0, 2, 8))
        report, folder = recover(self.log, budget=12)
        path = folder / "report.json"
        with patch("mosaic.execution.execute", side_effect=AssertionError("unexpected execution")):
            self.assertTrue(audit(self.log, path)["decision_replay"])
        patchfile = folder / "solution.patch"
        payload = patchfile.read_bytes()
        patchfile.write_bytes(payload + b" ")
        with self.assertRaisesRegex(ValueError, "patch"):
            audit(self.log, path)
        patchfile.write_bytes(payload)
        row = report["trace"][0]
        with self.log.db:
            self.log.db.execute(
                "UPDATE evidence SET record=? WHERE seq=?",
                (json.dumps({"passed": 7}), row["evidence"]),
            )
        with self.assertRaisesRegex(ValueError, "record bytes"):
            audit(self.log, path)

    def test_history_and_card(self):
        self.log.record("x", "end", tree(1))
        _, out = recover(self.log, budget=2)
        self.log.record("y", "later", tree(0, 2))
        self.assertTrue(audit(self.log, out / "report.json")["consistent"])
        card = out / "next.json"
        payload = json.loads(card.read_text())
        payload["goal"] = "some other goal"
        card.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, "handoff"):
            audit(self.log, out / "report.json")

    def test_added_worker_reindexes_failed_proposals(self):
        self.log.record("first", "terminal", tree(0, 9, 8))
        old, path = recover(self.log, budget=1)
        earlier = next(row for row in old["trace"] if row["role"] == "search")
        self.log.record("next", "terminal", tree(5, 0, 0))
        new, trial = recover(self.log, budget=0, reuse=True)
        self.assertEqual(new["attempts"], 0)
        self.assertEqual(new["carried_from"], path.name)
        self.assertEqual(new["cost"]["retained_trials"], 1)
        entry = next(row for row in new["trace"] if row["role"] == "retained")
        self.assertTrue(entry["cached"])
        self.assertNotEqual(entry["mask"], earlier["mask"])
        self.assertEqual(entry["tree"], earlier["tree"])
        self.assertEqual(entry["evidence"], earlier["evidence"])
        self.assertEqual(entry["duration"], 0)
        self.assertTrue(audit(self.log, trial / "report.json")["consistent"])
        # A parent remains independently addressable. Editing its
        # observation invalidates even the later derived decision.
        original = path / "report.json"
        old["trace"][-1]["tree"] = "0" * 64
        original.write_text(json.dumps(old))
        with self.assertRaisesRegex(ValueError, "prior report"):
            audit(self.log, trial / "report.json")

    def test_new_donor_can_supersede_cached_rejection(self):
        self.log.record("worker", "initial", tree(0, 4, 3))
        _, _ = recover(self.log, budget=2)
        self.log.record("second", "final", tree(1, 2))
        result, path = recover(self.log, budget=0, reuse=True)
        self.assertEqual(result["status"], "selected")
        self.assertNotIn("carried_from", result)
        self.assertTrue(audit(self.log, path / "report.json")["consistent"])

    def test_old_evidence_does_not_cross_environment_fingerprint(self):
        self.log.record("worker", "terminal", tree(0, 6, 8))
        recover(self.log, budget=1)
        self.log.record("peer", "terminal", tree(4, 0, 0))
        with patch.object(self.log.ws, "fingerprint", return_value="fresh"):
            new, path = recover(self.log, budget=0, reuse=True)
        self.assertEqual(new["cost"]["retained_trials"], 0)
        self.assertEqual(new["cost"]["cache_hits"], 0)
        self.assertTrue(audit(self.log, path / "report.json")["consistent"])

    def test_passing_recovery_survives_new_failed_input(self):
        self.log.record("x", "end", tree(1, 0, 8))
        self.log.record("y", "end", tree(0, 2, 8))
        prior, path = recover(self.log, budget=12)
        self.assertEqual(prior["status"], "recovered")
        self.log.record("late", "terminal", tree(5, 4, 3))
        current, folder = recover(self.log, budget=0, reuse=True)
        self.assertEqual(current["status"], "recovered")
        self.assertEqual(current["tree"], prior["tree"])
        self.assertTrue(current["new_over_failed_pool"])
        self.assertTrue(current["cross_run_required"])
        self.assertEqual(current["carried_from"], path.name)
        self.assertEqual(current["attempts"], 0)
        self.assertEqual(current["cost"]["retained_trials"], 1)
        self.assertEqual(len([r for r in current["trace"] if r["role"] == "input"]), 3)
        self.assertEqual(len(current["confirmations"]), 2)
        self.assertTrue(all(not c["cached"] for c in current["confirmations"]))
        self.assertTrue(audit(self.log, folder / "report.json")["decision_replay"])
        with self.log.db:
            self.log.db.execute(
                "DELETE FROM evidence WHERE seq=?", (prior["confirmations"][-1]["evidence"],)
            )
        with self.assertRaisesRegex(ValueError, "missing evidence"):
            audit(self.log, folder / "report.json")

    def test_passing_input_precedes_reused_recovery(self):
        self.log.record("x", "end", tree(1))
        self.log.record("y", "end", tree(0, 2))
        prior, _ = recover(self.log, budget=1)
        self.assertEqual(prior["status"], "recovered")
        self.log.record("late", "terminal", tree(1, 2))
        current, folder = recover(self.log, budget=0, reuse=True)
        self.assertEqual(current["status"], "selected")
        self.assertFalse(current["new_over_failed_pool"])
        self.assertNotIn("carried_from", current)
        self.assertTrue(audit(self.log, folder / "report.json")["consistent"])

    def test_measured_contradiction_blocks_old_solution(self):
        self.log.record("x", "end", tree(1))
        self.log.record("y", "end", tree(0, 2))
        prior, _ = recover(self.log, budget=1)
        self.assertEqual(prior["status"], "recovered")
        rec = self.log.evidence(prior["tree"], prior["fingerprint"], prior["confirmations"][-1])
        rec["passed"] ^= 1
        rec["checks"]["x"] = False
        self.log.measure(tree(1, 2), prior["fingerprint"], rec)
        self.log.record("late", "end", tree(0, 3))
        result, path = recover(self.log, budget=0, reuse=True)
        self.assertEqual(result["status"], "inconclusive")
        self.assertIn(prior["tree"], result["invalid_observations"])
        self.assertIsNone(result["winner"])
        self.assertFalse((path / "solution.patch").exists())
        self.assertTrue(audit(self.log, path / "report.json")["consistent"])
