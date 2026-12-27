import json
import sys
from unittest.mock import patch

from test_engine import SPEC, Project, tree

from mosaic.audit import audit
from mosaic.control import certify
from mosaic.engine import recover
from mosaic.extension import extend, stronger
from mosaic.ledger import Ledger
from mosaic.workspace import digest

EXTRA = {"a": ["{python}", "-c", "from code_under_test import f; exit(int(f()[2] != 0))"]}


class ExtensionTests(Project):
    def test_reuse_failures_only_and_preserve_costs(self):
        self.log.start_run("one", "worker", 0.25)
        self.log.record("one", "terminal", tree(1, 0, 8))
        self.log.finish_run("one", {"elapsed": 5, "status": "exit"})
        self.log.record("two", "terminal", tree(0, 2, 8))
        previous, old = recover(self.log, budget=8)
        self.assertTrue(previous["new_over_failed_pool"])
        before = self.log.export()
        dst = self.root / "stronger"
        parent = old / "report.json"
        response = extend(self.log, parent, EXTRA, dst)
        self.assertNotEqual(response["task"], previous["task"])
        self.assertEqual(response["source"], digest(previous))
        self.assertGreaterEqual(response["inherited_rejections"], 2)
        self.assertEqual(self.log.latest(), old.name)
        self.assertEqual(self.log.export(), before)
        self.assertTrue(audit(self.log, parent)["consistent"])
        with Ledger(dst) as child:
            self.assertEqual(child.runs(), self.log.runs())
            self.assertEqual(child.snapshots(), self.log.snapshots())
            self.assertIsNone(child.previous(previous["tree"], child.ws.fingerprint()))
            result, folder = recover(child, budget=8, reuse=True)
            self.assertEqual(result["status"], "recovered")
            self.assertTrue(result["new_over_failed_pool"])
            self.assertEqual(result["cost"]["recorded_agent_usd"], 0.25)
            self.assertIsNone(result["cost"]["total_agent_usd"])
            inherited = [r for r in result["trace"] if "inherited" in r]
            self.assertEqual(result["cost"]["inherited_rejections"], len(inherited))
            self.assertEqual(sum(r["role"] == "input" for r in inherited), 2)
            for row in inherited:
                source = previous["trace"][row["inherited"]["position"]]
                self.assertTrue(row["cached"])
                self.assertEqual(source["tree"], row["tree"])
                self.assertEqual(source["checks"], row["checks"])
                self.assertIn(False, row["checks"].values())
            self.assertTrue(all(c["passed"] == 15 for c in result["confirmations"]))
            self.assertFalse(any(c["cached"] for c in result["confirmations"]))
            self.assertTrue(audit(child, folder / "report.json")["consistent"])
            with self.assertRaisesRegex(ValueError, "separate gate"):
                certify(child, folder / "report.json", {**SPEC, "checks": EXTRA})
            with child.db:
                child.db.execute("DELETE FROM meta WHERE key='basis'")
            with self.assertRaisesRegex(ValueError, "missing source report"):
                audit(child, folder / "report.json")

    def test_changed_order_and_partial_resolution(self):
        spec = {k: v for k, v in SPEC.items() if k != "probe"}
        spec["checks"] = {
            "z": ["{python}", "-c", "from code_under_test import f; exit(int(f()[0]!=1))"],
            "b": ["{python}", "-c", "from code_under_test import f; exit(int(f()[1]!=2))"],
        }
        old = self.create(self.root / "first", spec)
        old.record("one", "end", tree(1, 0, 8))
        prior, path = recover(old, budget=0)
        self.assertEqual(prior["trace"][1]["passed"], 2)
        dst = self.root / "second"
        extend(old, path / "report.json", EXTRA, dst)
        with Ledger(dst) as child:
            key = digest(tree(1, 0, 8))
            seq, row = child.previous(key, child.ws.fingerprint())
            self.assertEqual(child.ws.names, ["a", "b", "z"])
            self.assertEqual((row["unknown"], row["passed"]), (1, 4))
            result, folder = recover(child, budget=0, reuse=True)
            self.assertEqual(result["cost"]["resolutions"], 1)
            self.assertTrue(audit(child, folder / "report.json")["consistent"])
            row["checks"]["b"] = True
            with child.db:
                child.db.execute("UPDATE evidence SET record=? WHERE seq=?", (json.dumps(row), seq))
            with self.assertRaisesRegex(ValueError, "record bytes"):
                audit(child, folder / "report.json")

    def test_correct_rejection_after_false_positive(self):
        self.log.record("first", "end", tree(1, 2))
        old, path = recover(self.log, budget=0)
        self.assertEqual(old["status"], "selected")
        dst = self.root / "stronger"
        extend(
            self.log,
            path / "report.json",
            {"counterexample": [sys.executable, "-c", "exit(1)"]},
            dst,
        )
        with Ledger(dst) as child:
            result, folder = recover(child, budget=0, reuse=True)
            self.assertIsNone(result["winner"])
            self.assertEqual(result["residual"]["missing"], ["counterexample"])
            self.assertTrue((folder / "next.json").is_file())
            self.assertTrue(audit(child, folder / "report.json")["consistent"])

    def test_rejects_overwrite_drift_and_superseded_input(self):
        self.log.record("first", "end", tree(1))
        _, folder = recover(self.log, budget=0)
        report = folder / "report.json"
        with self.assertRaisesRegex(ValueError, "new state"):
            extend(self.log, report, EXTRA, self.state)
        dst = self.root / "task"
        with (
            patch.object(self.ws, "fingerprint", return_value="new"),
            self.assertRaisesRegex(ValueError, "environment"),
        ):
            extend(self.log, report, EXTRA, dst)
        self.log.record("other", "terminal", tree(0, 2))
        with self.assertRaisesRegex(ValueError, "superseded"):
            extend(self.log, report, EXTRA, dst)
        self.assertFalse(dst.exists())
        for extra in ({}, {"x": ["true"]}, {"extra": SPEC["probe"]["argv"]}):
            with self.assertRaises(ValueError):
                stronger(SPEC, extra)
