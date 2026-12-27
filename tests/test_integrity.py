"""Regression fixtures for concealed failures at the Git and agent boundaries."""

import json
import sys
from unittest.mock import patch

from test_control import GATE
from test_engine import SPEC, Project, tree

from mosaic.audit import audit
from mosaic.cli import main
from mosaic.control import certify, drive, history_row, resume_point
from mosaic.edits import Space
from mosaic.engine import recover, solve, verify
from mosaic.execution import capture
from mosaic.workspace import git


class IntegrityTests(Project):
    def test_different_commands_required(self):
        self.log.record("first", "end", tree(1, 2))
        _, path = recover(self.log)
        copy = {**SPEC, "probe": {"names": ["z", "y", "x"], "argv": [sys.executable, "check.py"]}}
        with self.assertRaisesRegex(ValueError, "separate gate"):
            certify(self.log, path / "report.json", copy)

    def test_dependency_checks_rendered_tree(self):
        base = {**tree(), "notes": "foo foo\n"}
        left = {**tree(1, 2), "notes": "foo\n"}
        right = {**tree(), "notes": "foo foo foo\n"}
        target = {**tree(1, 2), "notes": base["notes"]}
        needs = {"code_under_test.py": ["notes"]}
        space = Space(base, [left, right], needs)
        self.assertEqual(space.render(space.full), target)

        def observe(t, role):
            return {"passed": int(t == target)}

        result = solve(space, ["both"], observe, budget=24)
        self.assertEqual(result["status"], "exhausted")
        self.assertFalse(space.valid(space.full))
        self.assertNotIn(space.full, space.universe()[0])
        (self.repo / "notes").write_text(base["notes"])
        git(self.repo, "add", "notes")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "dependency",
        )
        log = self.create(self.root / "other", {**GATE, "paths": list(base), "requires": needs})
        self.assertFalse(verify(log, target)["passed"])

    def test_certification_errors_return_inconclusive(self):
        self.log.record("one", "end", tree(1))
        self.log.record("two", "end", tree(0, 2))
        _, out = recover(self.log, budget=2)
        contract = {
            **GATE,
            "checks": {
                "exact": [
                    "{python}",
                    "-c",
                    "from code_under_test import f; raise SystemExit(2 if f()==(1,0,0) else int(f()!=(1,2,0)))",
                ]
            },
        }
        path = self.root / "acceptance.json"
        path.write_text(json.dumps(contract))
        with patch("mosaic.cli.emit") as output:
            status = main(
                [
                    "--state",
                    str(self.state),
                    "certify",
                    str(out / "report.json"),
                    "--gate",
                    str(path),
                ]
            )
        self.assertEqual(status, 2)
        decision = output.call_args.args[0]
        self.assertFalse(decision["passed"])
        self.assertEqual(decision["status"], "inconclusive")
        self.assertFalse(decision["votes"])

    def test_old_task_does_not_restart(self):
        self.log.record("one", "end", tree(1))
        _, folder = recover(self.log)
        self.log.record("two", "end", tree(0, 2))
        proposal, _ = recover(self.log)
        self.assertIsNotNone(proposal["winner"])
        self.assertTrue(audit(self.log, folder / "report.json")["consistent"])
        with self.assertRaisesRegex(ValueError, "superseded"):
            resume_point(self.log, folder / "next.json")

    def test_same_pool_later_recovery_retires_handoff(self):
        self.log.record("one", "end", tree(1))
        self.log.record("two", "end", tree(0, 2))
        _, old = recover(self.log, budget=0)
        result, _ = recover(self.log, budget=1)
        self.assertTrue(result["new_over_failed_pool"])
        with self.assertRaisesRegex(ValueError, "superseded"):
            resume_point(self.log, old / "next.json")

    def test_invalid_terminal_snapshot_stops_live_retry(self):
        sent = self.root / "attempts.txt"
        argv = [
            sys.executable,
            "-c",
            (
                f"from pathlib import Path; Path({str(sent)!r}).open('a').write('!'); "
                "Path('code_under_test.py').write_bytes(bytes(1))"
            ),
        ]
        plan = {
            "reserve_usd": 2,
            "agents": [
                {"name": "worker", "limit": 2, "argv": argv, "timeout": 60, "reserve_usd": 1}
            ],
        }
        with self.assertRaises(ValueError):
            drive(self.log, plan)
        self.assertEqual(sent.read_text(), "!")
        with self.assertRaisesRegex(ValueError, "interrupted"):
            drive(self.log, plan)
        self.assertEqual(sent.read_text(), "!")
        self.assertEqual(len(self.log.runs()), 1)

    def test_graded_terminal_is_immutable(self):
        capture(
            self.log, "trial", [sys.executable, "-c", "raise SystemExit(3)"], agent="a", usd=0.2
        )
        before = history_row(self.log, GATE, "forms")
        self.assertFalse(before["outcomes"]["a"]["passed"])
        with self.assertRaisesRegex(ValueError, "closed|completed"):
            self.log.record("trial", "terminal", tree(1, 2))
        self.assertEqual(history_row(self.log, GATE, "forms"), before)

    def test_reused_contradictions_and_unstable_confirmation_audit(self):
        marker = self.root / "seen"
        program = (
            "from pathlib import Path\n"
            "from code_under_test import f\n"
            f"m=Path({str(marker)!r})\n"
            "if f()!=(1,0,0) or m.exists(): raise SystemExit(1)\n"
            "m.touch()\n"
        )
        log = self.create(
            self.root / "unstable", {**GATE, "checks": {"first": ["{python}", "-c", program]}}
        )
        log.record("a", "end", tree(1))
        first, folder = recover(log, budget=0)
        self.assertEqual(first["status"], "unstable")
        self.assertTrue(audit(log, folder / "report.json")["consistent"])
        later, retry = recover(log, budget=0, reuse=True)
        with self.subTest("conflict"):
            self.assertEqual(later["status"], "inconclusive")
            self.assertFalse(later["exhaustive"])
            self.assertTrue(audit(log, retry / "report.json")["consistent"])
        with log.db:
            log.db.execute(
                "DELETE FROM evidence WHERE seq=?", (first["confirmations"][0]["evidence"],)
            )
        with self.assertRaisesRegex(ValueError, "evidence"):
            audit(log, folder / "report.json")

    def test_regression_alongside_batch_and_name_collision(self):
        gate = ["{python}", "-c", "from code_under_test import f; assert f()[0]!=1"]
        log = self.create(self.root / "joint", {**SPEC, "checks": {"regression": gate}})
        log.record("public-only", "terminal", tree(1, 2))
        result, _ = recover(log, budget=0)
        self.assertIsNone(result["winner"])
        row = result["trace"][1]
        self.assertEqual(row["checks"], {"x": True, "y": True, "z": True, "regression": False})
        self.assertEqual(result["residual"]["missing"], ["regression"])
        with self.assertRaisesRegex(ValueError, "distinct"):
            self.create(self.root / "collision", {**SPEC, "checks": {"x": gate}})

    def test_provider_repairs_last_failed_branch(self):
        base = "def ceil_count(x):\n    return int(x)\n"
        field = {"counts.py": base}
        docs = {"counts.py": "from math import ceil\n" + base}
        fix = {"counts.py": base.replace("int(x)", "ceil(x)")}
        space = Space(field, [docs, fix])

        def check(t, role):
            values = {}
            exec(t["counts.py"], values)  # noqa: S102 - fixture
            try:
                passed = values["ceil_count"](1.3) == 2
            except NameError:
                passed = False
            return {"passed": int(passed) | 2}

        result = solve(space, ["ceil", "parse"], check, budget=1)
        self.assertEqual(result["status"], "recovered")
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "link")
        self.assertEqual(
            space.render(result["winner"])["counts.py"],
            "from math import ceil\n" + fix["counts.py"],
        )
