"""Interrupt the independent gate without losing earlier observations."""

import io
import json
import sqlite3
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from test_control import GATE
from test_engine import Project, tree

from mosaic.cli import main
from mosaic.control import certify
from mosaic.engine import recover
from mosaic.execution import evaluate
from mosaic.workspace import canonical, digest

# Stop the CLI abruptly after a committed confirmation, with the next
# evaluation reserved. No finally block or in-process object can help it.
STOP = """import os
from mosaic import control, cli
actual = control.evaluate
calls = 0
def stop(*args, **kwargs):
    global calls
    if calls == 4:
        os._exit(78)
    calls += 1
    return actual(*args, **kwargs)
control.evaluate = stop
raise SystemExit(cli.main())
"""


class CertificationResume(Project):
    def setUp(self):
        super().setUp()
        self.log.record("one", "terminal", tree(1))
        self.log.record("two", "terminal", tree(0, 2))
        self.log.record("duplicate", "terminal", tree(1))
        self.solution, folder = recover(self.log, budget=1)
        self.report = folder / "report.json"

    def interrupt(self, before, gate=GATE, *, resume=False, **options):
        count = 0

        def run(*args, **kwargs):
            nonlocal count
            if count == before:
                raise KeyboardInterrupt
            count += 1
            return evaluate(*args, **kwargs)

        key = "resume" if resume else "checkpoint"
        with patch("mosaic.control.evaluate", run), self.assertRaises(KeyboardInterrupt):
            certify(self.log, self.report, gate, **{key: "trial"}, **options)

    def inspect(self, *, error=False):
        output, errors = io.StringIO(), io.StringIO()
        with (
            redirect_stdout(output),
            redirect_stderr(errors),
            patch("mosaic.control.evaluate", side_effect=AssertionError("unexpected test")),
        ):
            code = main(["--state", str(self.state), "inspect", "--certification", "trial"])
        if error:
            self.assertEqual(code, 2)
            self.assertFalse(output.getvalue())
            self.assertIn("mosaic:", errors.getvalue())
            return None
        self.assertEqual(code, 0, errors.getvalue())
        return json.loads(output.getvalue())

    def test_cli_crash_reopen_fresh_confirmations_and_cost(self):
        db = self.log.db
        before = self.log.export()
        metadata = dict(db.execute("SELECT * FROM meta"))
        schema = list(db.execute("SELECT * FROM sqlite_schema"))
        gate = self.root / "accept.json"
        gate.write_text(json.dumps(GATE))
        args = ["--state", self.state, "certify", self.report, "--gate", gate]
        root = Path(__file__).resolve().parents[1]
        interrupted = subprocess.run(
            [sys.executable, "-B", "-c", STOP, *args, "--checkpoint", "trial"],
            capture_output=True,
            cwd=root,
            timeout=120,
            check=False,
        )
        self.assertEqual(interrupted.returncode, 78, interrupted.stderr)
        self.assertEqual(db.execute("PRAGMA quick_check").fetchone(), ("ok",))
        self.assertEqual(list(db.execute("SELECT * FROM sqlite_schema")), schema)
        self.assertEqual(self.log.export(), before)
        head, checksum = json.loads(
            db.execute("SELECT value FROM meta WHERE key='certify:trial'").fetchone()[0]
        )
        self.assertEqual(digest(head), checksum)
        self.assertEqual(head["count"], 4)
        self.assertEqual(head["pending"], {"role": "confirmation", "tree": self.solution["tree"]})
        progress = self.inspect()
        self.assertEqual(progress["status"], "unfinished")
        self.assertEqual(progress["completed_evaluations"], 4)
        self.assertEqual(progress["pending"], head["pending"])
        resumed = subprocess.run(
            [sys.executable, "-B", "-m", "mosaic", *args, "--resume", "trial"],
            capture_output=True,
            cwd=root,
            timeout=120,
            check=True,
        )
        receipt = json.loads(resumed.stdout)
        self.assertTrue(receipt["new_over_failed_pool"])
        self.assertEqual(len(receipt["confirmations"]), 2)
        progress = receipt["checkpoint"]
        self.assertTrue(progress["resumed"])
        self.assertEqual(
            progress["reused_inputs"], sorted({s["tree"] for s in self.log.snapshots()})
        )
        self.assertEqual(progress["interrupted"], [head["pending"]])
        self.assertEqual([r["role"] for r in progress["previous"]], ["base", "confirmation"])
        self.assertEqual(progress["current_test_processes"], 3)
        self.assertEqual(progress["completed_test_processes"], 7)
        fresh = [receipt["base"], *receipt["confirmations"]]
        records = [*fresh, *receipt["inputs"], *progress["previous"]]
        self.assertAlmostEqual(progress["current_test_seconds"], sum(r["seconds"] for r in fresh))
        self.assertAlmostEqual(
            progress["completed_test_seconds"], sum(r["seconds"] for r in records)
        )
        after = dict(db.execute("SELECT * FROM meta"))
        self.assertEqual(json.loads(after["certify:trial"])[0]["closed"], digest(receipt))
        self.assertEqual(json.loads(after["certify-receipt:trial"]), receipt)
        self.assertEqual(
            self.inspect(),
            {"status": "recorded", "receipt": receipt, "receipt_digest": digest(receipt)},
        )
        self.assertEqual({k: after[k] for k in metadata}, metadata)
        with patch("mosaic.control.evaluate", wraps=evaluate) as check:
            with self.assertRaisesRegex(ValueError, "finished"):
                certify(self.log, self.report, GATE, resume="trial")
            with self.assertRaisesRegex(ValueError, "already used"):
                certify(self.log, self.report, GATE, checkpoint="trial")
            self.assertEqual(check.call_count, 0)
            plain = certify(self.log, self.report, GATE)
            self.assertEqual(check.call_count, 5)
        self.assertNotIn("checkpoint", plain)
        self.assertEqual(dict(db.execute("SELECT * FROM meta")), after)
        self.assertEqual(self.log.export(), before)
        with db:
            db.execute(
                "UPDATE meta SET value=? WHERE key='certify-receipt:trial'",
                (canonical({**receipt, "passed": False}),),
            )
        self.inspect(error=True)

    def test_two_interruptions_and_earlier_inconsistency(self):
        # Simulated external state outside the fingerprint. A later
        # stable pass cannot erase a rejection from a prior invocation.
        marker = self.root / "enabled"
        script = f"from pathlib import Path;from code_under_test import f;assert f()==(1,2,0) and Path({str(marker)!r}).exists()"
        gate = {**GATE, "checks": {"conditional": ["{python}", "-c", script]}}
        self.interrupt(2, gate)
        self.interrupt(3, gate, resume=True)
        marker.touch()
        result = certify(self.log, self.report, gate, resume="trial")
        self.assertTrue(all(r["passed"] for r in result["confirmations"]))
        self.assertEqual(result["status"], "inconclusive")
        self.assertFalse(result["passed"] or result["new_over_failed_pool"] or result["votes"])
        progress = result["checkpoint"]
        self.assertEqual(len(progress["interrupted"]), 2)
        self.assertFalse(progress["previous"][-1]["passed"])
        self.assertEqual(progress["completed_test_processes"], 8)

    def test_bad_observation_does_not_silently_become_a_rejection(self):
        marker = self.root / "ready"
        script = f"from pathlib import Path;from code_under_test import f;raise SystemExit(3 if f()==(1,0,0) and not Path({str(marker)!r}).exists() else int(f()!=(1,2,0)))"
        gate = {**GATE, "checks": {"flaky": ["{python}", "-c", script]}}
        self.interrupt(3, gate)
        marker.touch()
        result = certify(self.log, self.report, gate, resume="trial")
        self.assertEqual(result["status"], "inconclusive")
        self.assertEqual(result["checkpoint"]["reused_inputs"], [digest(tree(0, 2))])
        self.assertIn("exit 3", result["checkpoint"]["previous"][-1]["error"])
        self.assertEqual(result["checkpoint"]["current_test_processes"], 4)

    def test_contract_pool_and_checkpoint_identity_checked_before_execution(self):
        script = self.root / "independent.py"
        script.write_text("raise SystemExit(1)")
        gate = {**GATE, "checks": {"alternate": ["{python}", str(script)]}}
        self.interrupt(2, gate)
        with patch("mosaic.control.evaluate", side_effect=AssertionError("unexpected evaluation")):
            for options in (
                {"resume": "trial", "repeat": 1},
                {"resume": "missing"},
                {"checkpoint": "../other"},
                {"resume": "trial", "refine_to": self.root / "child"},
                {"resume": "trial", "checkpoint": "other"},
            ):
                with self.subTest(**options), self.assertRaises(ValueError):
                    certify(self.log, self.report, gate, **options)
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                certify(self.log, self.report, GATE, resume="trial")
            script.write_text("raise SystemExit(0)")
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                certify(self.log, self.report, gate, resume="trial")
            script.write_text("raise SystemExit(1)")
            self.log.record("new", "terminal", tree(1))
            with self.assertRaisesRegex(ValueError, "pool changed"):
                certify(self.log, self.report, gate, resume="trial")

    def test_a_damaged_record_is_never_reused(self):
        self.interrupt(2)
        db = self.log.db
        head_key = "certify:trial"
        key = "certify:trial:1"
        before = dict(db.execute("SELECT * FROM meta"))
        for record_key, data in (
            (head_key, []),
            (head_key, [None, ""]),
            (head_key, {}),
            (key, [True]),
            (key, [None, None, 0]),
            (key, "broken"),
        ):
            with db:
                db.execute("UPDATE meta SET value=? WHERE key=?", (canonical(data), record_key))
            self.inspect(error=True)
            with db:
                db.execute("UPDATE meta SET value=? WHERE key=?", (before[record_key], record_key))
        original = json.loads(
            db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()[0]
        )
        with patch("mosaic.control.evaluate", side_effect=AssertionError("unexpected evaluation")):
            for field, value in (("passed", 0), ("checks", {}), ("seconds", 1000)):
                record = [original[0], {**original[1], field: value}, original[2]]
                with db:
                    db.execute("UPDATE meta SET value=? WHERE key=?", (canonical(record), key))
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "checkpoint"):
                    certify(self.log, self.report, GATE, resume="trial")
            with db:
                db.execute("DELETE FROM meta WHERE key=?", (key,))
            with self.assertRaisesRegex(ValueError, "missing checkpoint"):
                certify(self.log, self.report, GATE, resume="trial")

    def test_rejected_checkpoint_refines_only_once(self):
        destination = self.root / "refined"
        command = "from code_under_test import f; assert f()[0]==3"
        gate = {**GATE, "checks": {"extra": ["{python}", "-c", command]}}
        self.interrupt(2, gate, refine_to=destination)
        self.assertFalse(destination.exists())
        result = certify(self.log, self.report, gate, resume="trial", refine_to=destination)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["refinement"]["checks"], ["extra"])
        self.assertEqual(len(result["checkpoint"]["reused_inputs"]), 1)
        self.assertEqual(result["checkpoint"]["current_test_processes"], 4)
        self.assertTrue((destination / "mosaic.sqlite3").exists())
        with (
            patch("mosaic.control.evaluate", side_effect=AssertionError("repeated effect")),
            self.assertRaisesRegex(ValueError, "new state directory"),
        ):
            certify(self.log, self.report, gate, resume="trial", refine_to=destination)

    def test_failed_commit_rolls_back_the_result_with_its_position(self):
        db = self.log.db
        db.execute("""CREATE TEMP TRIGGER fail_update BEFORE INSERT ON meta
                   WHEN NEW.key='certify:trial'
                   AND EXISTS (SELECT 1 FROM meta WHERE key='certify:trial:1')
                   BEGIN SELECT RAISE(ABORT, 'simulate interrupted commit'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "interrupted commit"):
            certify(self.log, self.report, GATE, checkpoint="trial")
        db.execute("DROP TRIGGER fail_update")
        pending = self.inspect()
        self.assertEqual(pending["completed_evaluations"], 1)
        self.assertEqual(pending["pending"]["role"], "input")
        self.assertIsNone(
            db.execute("SELECT value FROM meta WHERE key='certify:trial:1'").fetchone()
        )
        result = certify(self.log, self.report, GATE, resume="trial")
        self.assertTrue(result["passed"])
        self.assertFalse(result["checkpoint"]["reused_inputs"])
        self.assertEqual(result["checkpoint"]["interrupted"], [pending["pending"]])
