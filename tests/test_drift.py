"""An edited test input or new contrary observation cannot justify a live decision."""

from unittest.mock import patch

from test_engine import SPEC, Project, tree

from mosaic.audit import audit
from mosaic.control import history_row, resume_point
from mosaic.engine import recover, verify
from mosaic.execution import execute
from mosaic.workspace import digest


class DriftTests(Project):
    def threshold_spec(self):
        self.limit = self.root / "minimum.txt"
        self.limit.write_text("2")
        code = """from code_under_test import f
import sys
from pathlib import Path
raise SystemExit(int(f()[0]<int(Path(sys.argv[1]).read_text())))
"""
        return {
            "version": 1,
            "goal": "meet current minimum",
            "paths": SPEC["paths"],
            "checks": {"minimum": ["{python}", "-c", code, str(self.limit)]},
        }

    def edit_threshold(self, *args, **kwargs):
        # Simulate a developer saving new configuration during a check.
        record = execute(*args, **kwargs)
        self.limit.write_text("1")
        return record

    def test_verify_does_not_charge_old_result_to_new_threshold(self):
        log = self.create(self.root / "checks", self.threshold_spec())
        with (
            patch("mosaic.execution.execute", self.edit_threshold),
            self.assertRaisesRegex(ValueError, "environment changed"),
        ):
            verify(log, tree(1))
        self.assertIsNone(log.previous(digest(tree(1)), log.ws.fingerprint()))
        self.assertTrue(verify(log, tree(1))["passed"])

    def test_recovery_does_not_keep_mixed_observations(self):
        log = self.create(self.root / "changed", self.threshold_spec())
        log.record("agent", "terminal", tree(1))
        identity = log.ws.fingerprint()
        with (
            patch("mosaic.execution.execute", self.edit_threshold),
            self.assertRaisesRegex(ValueError, "environment changed"),
        ):
            recover(log, budget=1)
        self.assertIsNone(log.previous(digest(tree(1)), identity))
        self.assertIsNone(log.latest())
        result, _ = recover(log, budget=1, reuse=True)
        self.assertEqual(result["status"], "selected")
        self.assertFalse(result["new_over_failed_pool"])

    def test_history_uses_one_gate_identity(self):
        gate = self.threshold_spec()
        with (
            patch("mosaic.execution.execute", self.edit_threshold),
            self.assertRaisesRegex(ValueError, "environment changed"),
        ):
            history_row(self.log, gate, "trial")

    def test_detects_drift_even_when_an_optional_profile_failed(self):
        self.threshold_spec()
        spec = {
            **SPEC,
            "paths": [*SPEC["paths"], "config.py"],
            "probe": {**SPEC["probe"], "argv": [*SPEC["probe"]["argv"], str(self.limit)]},
        }
        log = self.create(self.root / "regions", spec)
        log.record("both", "terminal", {**tree(1, 0, 1), "config.py": "extra = True\n"})

        def changed(*args, **kwargs):
            if "MOSAIC_COVERAGE" in kwargs.get("env", {}):
                return self.edit_threshold(*args, **kwargs)
            return execute(*args, **kwargs)

        with (
            patch("mosaic.execution.execute", changed),
            self.assertRaisesRegex(ValueError, "environment changed"),
        ):
            recover(log, coverage=True, budget=1)
        self.assertIsNone(log.latest())

    def test_changed_outcome_on_a_different_input_retires_the_card(self):
        flag = self.root / "complete"
        cmd = f"""from code_under_test import f
from pathlib import Path
import json
x,y,z=f()
success=x==0 and y==2 and Path({str(flag)!r}).exists()
print(json.dumps(dict(x=x==1 or success,y=y==2,z=z==6 or success)))
"""
        spec = {**SPEC, "probe": {"names": ["x", "y", "z"], "argv": ["{python}", "-c", cmd]}}
        log = self.create(self.root / "card", spec)
        log.record("a", "terminal", tree(1, 2, 5))
        log.record("b", "terminal", tree(0, 2, 5))
        result, out = recover(log, budget=0)
        self.assertEqual(result["residual"]["missing"], ["z"])
        flag.touch()
        self.assertTrue(verify(log, tree(0, 2, 5))["passed"])
        self.assertTrue(audit(log, out / "report.json")["consistent"])
        with self.assertRaisesRegex(ValueError, "superseded|contradict"):
            resume_point(log, out / "next.json")

    def test_an_independent_better_solution_invalidates_an_old_diagnosis(self):
        self.log.record("a", "terminal", tree(1))
        _, out = recover(self.log, budget=0)
        self.assertTrue(verify(self.log, tree(1, 2))["passed"])
        with self.assertRaisesRegex(ValueError, "superseded"):
            resume_point(self.log, out / "next.json")

    def test_timeout_still_recovers_but_cannot_silently_retry_on_resume(self):
        from mosaic.control import drive

        plan = {
            "agents": [
                {
                    "argv": ["{python}", "-c", "import time; time.sleep(60)"],
                    "name": "editor",
                    "limit": 2,
                    "reserve_usd": 1,
                    "timeout": 0.15,
                }
            ],
            "reserve_usd": 2,
            "search_budget": 0,
        }
        for _ in range(2):
            report = drive(self.log, plan)
            self.assertEqual(report["calls"], {"editor": 1})
            self.assertEqual(report["history"][-1]["inspect_timeout"], self.log.runs()[0]["run"])
            self.assertEqual(len(self.log.runs()), 1)
            self.assertEqual(self.log.runs()[0]["outcome"]["status"], "timeout")
        other = self.create(self.root / "explicit", SPEC)
        again = drive(other, {**plan, "on_timeout": "continue"})
        self.assertEqual(again["calls"], {"editor": 2})

    def test_disagreement_on_a_previously_skipped_check_retires_the_donor(self):
        flag = self.root / "changed"
        spec = {
            **SPEC,
            "probe": {
                "names": ["a", "b", "c", "never"],
                "argv": [
                    "{python}",
                    "-c",
                    (
                        "import json; from code_under_test import f; x=f()[0]; "
                        "print(json.dumps(dict(a=x==0,b=x==0,c=x==2,never=False)))"
                    ),
                ],
            },
            "checks": {
                "late": [
                    "{python}",
                    "-c",
                    (
                        "from pathlib import Path; from code_under_test import f; "
                        f"raise SystemExit(int(not(f()[0]==2 and Path({str(flag)!r}).exists())))"
                    ),
                ]
            },
            "defer": ["late"],
        }
        log = self.create(self.root / "skipped", spec)
        other = tree(2)
        log.record("disputed", "terminal", other)
        report, folder = recover(log, budget=0)
        self.assertEqual(report["trace"][1]["unknown"], 16)
        self.assertEqual(report["residual"]["incompatible"], ["never"])
        for _ in range(2):
            self.assertFalse(verify(log, other)["runs"][0]["checks"]["late"])
        self.assertFalse(log.disputed(report))
        _, live = resume_point(log, folder / "next.json")
        self.assertEqual(live["examples"]["by_tree"], {digest(other): ["c"]})
        flag.touch()
        self.assertTrue(verify(log, other)["runs"][0]["checks"]["late"])
        self.assertTrue(audit(log, folder / "report.json")["consistent"])
        self.assertTrue(log.disputed(report))
        with self.assertRaisesRegex(ValueError, "superseded"):
            resume_point(log, folder / "next.json")
        for reuse in (False, True):
            new, path = recover(log, budget=0, reuse=reuse)
            self.assertEqual(new["status"], "inconclusive")
            row = new["trace"][1]
            self.assertIsNone(row["passed"])
            self.assertEqual(row["error"], "contradictory measurements")
            self.assertIn("against", row["contradiction"])
            self.assertTrue(audit(log, path / "report.json")["consistent"])
        with log.db:
            log.db.execute(
                "DELETE FROM evidence WHERE seq=?",
                (row["contradiction"]["against"]["evidence"],),
            )
        with self.assertRaisesRegex(ValueError, "missing evidence"):
            audit(log, path / "report.json")
