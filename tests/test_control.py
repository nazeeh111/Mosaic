import json
import sys
from pathlib import Path
from unittest.mock import patch

from test_engine import SPEC, Project, tree

from mosaic.cli import main
from mosaic.control import certify, drive, resume_point
from mosaic.engine import recover
from mosaic.search import fit
from mosaic.workspace import digest

GATE = {
    "version": 1,
    "goal": "Check the return value as a whole.",
    "paths": SPEC["paths"],
    "checks": {"exact": ["{python}", "-c", "from code_under_test import f; assert f()==(1,2,0)"]},
}


class ControlTests(Project):
    def test_certify_rejects_an_incorrect_contract_and_tampered_bytes(self):
        self.log.record("x", "end", tree(1))
        self.log.record("y", "end", tree(0, 2))
        _, out = recover(self.log, budget=1)
        report = out / "report.json"
        with self.assertRaises(ValueError):
            certify(self.log, report, SPEC)
        invalid = {**GATE, "checks": {"bad": ["{python}", "-c", "pass"]}}
        self.assertFalse(certify(self.log, report, invalid)["passed"])
        receipt = certify(self.log, report, GATE)
        self.assertTrue(receipt["new_over_failed_pool"])
        self.assertEqual(set(receipt["contributors"]["by_run"]), {"x", "y"})
        self.assertTrue(receipt["contributors"]["minimum_cardinality"])
        self.assertTrue(receipt["votes"])
        self.assertEqual(len(receipt["confirmations"]), 2)
        with self.assertRaises(ValueError):
            recover(self.log, policy=fit([receipt]))
        (out / "solution.patch").write_bytes(b"")
        with self.assertRaises(ValueError):
            certify(self.log, report, GATE)

    def test_certifies_the_exact_report_that_was_audited(self):
        self.log.record("a", "end", tree(1))
        self.log.record("b", "end", tree(0, 2))
        report, out = recover(self.log, budget=1)
        path = out / "report.json"
        original = Path.read_bytes
        self.assertTrue(report["new_over_failed_pool"])

        def change_after_read(target):
            data = original(target)
            if target == path:
                path.write_text(json.dumps({**report, "new_over_failed_pool": False}))
            return data

        with patch.object(Path, "read_bytes", change_after_read):
            result = certify(self.log, path, GATE, repeat=1)
        self.assertEqual(result["report"][:20], out.name)
        self.assertTrue(result["new_over_failed_pool"])
        with self.assertRaises(ValueError):
            certify(self.log, path, GATE, repeat=1)

    def test_stale_residual_cannot_run(self):
        self.log.record("a", "end", tree(1))
        _, out = recover(self.log)
        point = out / "next.json"
        current, _ = resume_point(self.log, point)
        self.assertEqual(current, tree(1))
        wrong = json.loads(point.read_text())
        wrong["missing"] = []
        point.write_text(json.dumps(wrong))
        with self.assertRaises(ValueError):
            resume_point(self.log, point)

    def test_adaptive_driver_reuses_checks_and_stops_after_recovery(self):
        # Offline deterministic subprocesses, each wrong in isolation.
        def proposal(x, y):
            return [
                sys.executable,
                "-c",
                f"""from pathlib import Path
import json,os
task=json.loads(os.environ['MOSAIC_TASK'])
assert task['resume']['missing']
Path("code_under_test.py").write_text({tree(x, y, 9)["code_under_test.py"]!r})
raise SystemExit(7)
""",
            ]

        agents = [
            {
                "name": n,
                "checks": [n],
                "limit": 2,
                "argv": proposal(x, y),
                "reserve_usd": 0.25,
                "timeout": 10,
            }
            for n, x, y in [("x", 1, 0), ("y", 0, 2)]
        ]
        plan = {"agents": agents, "reserve_usd": 1.0, "search_budget": 6}
        result = drive(self.log, plan)
        self.assertTrue(result["solved"])
        self.assertEqual(result["calls"], {"x": 1, "y": 1})
        self.assertEqual(result["reserved_usd"], 0.50)
        self.assertEqual([r["outcome"]["exit"] for r in self.log.runs()], [7, 7])
        second = drive(self.log, plan)
        self.assertEqual(len(second["history"]), 1)
        self.assertEqual(len(self.log.runs()), 2)

    def test_driver_reservation_is_persistent(self):
        a = {
            "name": "s",
            "limit": 4,
            "argv": [sys.executable, "-c", "pass"],
            "reserve_usd": 1,
            "timeout": 10,
        }
        plan = {"agents": [a], "reserve_usd": 1}
        self.assertFalse(drive(self.log, plan)["solved"])
        self.assertFalse(drive(self.log, plan)["solved"])
        self.assertEqual(len(self.log.runs()), 1)
        other = {**plan, "reserve_usd": 2}
        self.log.start_run("drive-" + digest(other)[:16] + "/1", "s", None)
        with self.assertRaises(ValueError):
            drive(self.log, other)

    def test_cli_dirty_tree_and_imports(self):
        def cli(*args):
            with patch("mosaic.cli.emit") as output:
                code = main(["--state", str(self.state), *map(str, args)])
                return code, output.call_args.args[0]

        for label, snap in [("north", tree(1, 0, 6)), ("south", tree(0, 2, 6))]:
            (self.repo / "code_under_test.py").write_text(snap["code_under_test.py"])
            self.assertEqual(cli("snapshot", label)[1]["tree"], digest(snap))
        code, r = cli("recover", "--budget", "3")
        self.assertEqual(code, 0)
        out = Path(r["directory"])
        code, verified = cli("verify", "--patch", out / "solution.patch")
        self.assertEqual(code, 0)
        self.assertTrue(verified["passed"])
        code, r = cli("verify", "--worktree", self.repo)
        self.assertEqual(code, 1)
        self.assertFalse(r["passed"])
        saved = self.root / "bundled.json"
        saved.write_text(json.dumps(cli("export")[1]))
        code, r = cli("import", saved, "--prefix", "peer")
        self.assertEqual(len(self.log.snapshots()), 4)
        self.assertEqual(cli("inspect", "--evidence", "1")[1]["tree"], digest(tree()))

    def test_route_learns_from_failed_agents_and_can_stop(self):
        from mosaic.control import history_row
        from mosaic.routing import Router

        rows = [
            {
                "task": "previous",
                "family": "f",
                "outcomes": {
                    "quick": {"passed": False, "usd": 0.03},
                    "strong": {"passed": True, "usd": 0.20},
                    "slow": {"passed": False, "usd": 0.10},
                },
            }
        ]

        def actor(name, amount, body):
            return {
                "name": name,
                "reserve_usd": amount,
                "usd": amount,
                "timeout": 15,
                "limit": 1,
                "argv": [sys.executable, "-c", body],
            }

        plan = {
            "agents": [
                actor("slow", 0.1, "raise RuntimeError()"),
                actor("quick", 0.03, "pass"),
                actor(
                    "strong",
                    0.20,
                    f"from pathlib import Path;Path('code_under_test.py').write_text({tree(1, 2)['code_under_test.py']!r})",
                ),
            ],
            "routing": {"first": "quick", "loss_usd": 1, "attempts": 2},
            "reserve_usd": 0.3,
        }
        outcome = drive(self.log, plan, router=Router(rows))
        self.assertTrue(outcome["solved"])
        self.assertEqual(outcome["calls"], {"quick": 1, "strong": 1, "slow": 0})
        self.assertEqual(outcome["history"][1]["routing"]["next"], "strong")
        emitted = history_row(self.log, GATE, "f")
        self.assertEqual(
            emitted["outcomes"],
            {"quick": {"passed": False, "usd": 0.03}, "strong": {"passed": True, "usd": 0.20}},
        )
        with self.assertRaises(ValueError):
            drive(self.log, plan, router=Router([emitted]))

    def test_evidence_priced_retries_start_from_base_and_share_repairs(self):
        from mosaic.control import history_row
        from mosaic.routing import Router

        agent = "fresh"
        results = {
            "passed": False,
            "usd": 0.2,
            "trials": [
                {"passed": False, "usd": 0.2, "seconds": 1.2},
                {"passed": True, "usd": 0.2, "seconds": 1.5},
            ],
        }
        rows = [{"task": "training", "outcomes": {agent: results}}]
        router = Router(rows)
        script = f"""from pathlib import Path
import json,os
p=Path("code_under_test.py")
assert p.read_text()=={tree()["code_under_test.py"]!r}
assert json.loads(os.environ["MOSAIC_TASK"])["resume"] is None
x={tree(1, 0, 7)["code_under_test.py"]!r}
y={tree(0, 2, 7)["code_under_test.py"]!r}
temp=p.with_suffix(".tmp")
temp.write_text(x if os.environ["MOSAIC_RUN"].endswith("/1") else y)
temp.replace(p)
raise SystemExit(13)
"""
        plan = {
            "reserve_usd": 0.4,
            "routing": {"strategy": "fixed", "loss_usd": 1, "second_usd": 0},
            "agents": [
                {
                    "name": agent,
                    "limit": 2,
                    "reserve_usd": 0.2,
                    "usd": 0.2,
                    "argv": [sys.executable, "-c", script],
                    "timeout": 60,
                }
            ],
        }
        request = self.root / "r.json"
        request.write_text(json.dumps({**plan["routing"], "agents": [agent]}))
        path = self.root / "trials.jsonl"
        path.write_text(json.dumps(rows[0]) + "\n")
        with patch("mosaic.cli.emit") as output:
            code = main(["route", str(request), "--history", str(path)])
        self.assertEqual(code, 0)
        self.assertEqual(output.call_args.args[0]["policy"]["second"], agent)
        result = drive(self.log, plan, router=router)
        self.assertTrue(result["solved"])
        self.assertEqual(result["history"][-1]["status"], "recovered")
        self.assertEqual([x["exit"] for x in result["history"][:-1]], [13, 13])
        self.assertEqual(result["calls"], {agent: 2})
        self.assertAlmostEqual(result["reserved_usd"], 0.4)
        self.assertTrue(drive(self.log, plan, router=router)["solved"])
        self.assertEqual(len(self.log.runs()), 2)
        row = history_row(self.log, GATE, "local", repeats=True)
        trials = row["outcomes"][agent]["trials"]
        self.assertEqual([r["passed"] for r in trials], [False, False])
        self.assertTrue(all(r["seconds"] > 0 for r in trials))
        # The measured failures should make another identical wager unattractive.
        self.assertIsNone(Router([row]).pair([agent], strategy="duration", loss_usd=1)["next"])

    def test_sparse_or_incompatible_history_cannot_authorize_retry(self):
        from mosaic.routing import Router

        r = Router([{"task": "old", "outcomes": {"a": {"passed": True, "usd": 0.1}}}])
        with self.assertRaisesRegex(ValueError, "complete history"):
            r.pair(["a"], strategy="fixed")
        with self.assertRaisesRegex(ValueError, "unsupported options"):
            drive(
                self.log,
                {"agents": [], "reserve_usd": 0, "routing": {"strategy": "fixed", "attempts": 1}},
                router=r,
            )
        self.assertFalse(self.log.runs())
