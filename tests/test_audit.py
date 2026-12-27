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
