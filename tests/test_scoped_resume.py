"""Gate observations keep their projected identities across a process restart."""

from unittest.mock import patch

from test_engine import Project
from test_isolation import TASK, A, check, seed

from mosaic.control import certify
from mosaic.engine import recover
from mosaic.execution import evaluate, execute
from mosaic.ledger import Ledger
from mosaic.workspace import digest

GATE = {
    **TASK,
    "checks": {"local": check(A), "integration": check("P('a').exists() and P('b').exists()")},
    "isolate": {"local": ["a"]},
    "defer": [],
}


class ScopedResume(Project):
    def setUp(self):
        super().setUp()
        self.task = self.create(self.root / "scoped", TASK)
        seed(self.task)
        report, folder = recover(self.task, budget=1, reuse=True, repeat=1)
        self.path = folder / "report.json"
        self.winner = report["tree"]

    def interrupt(self, gate, **options):
        # Stop after committing both donors. Their actual checks must
        # participate in certification even when no donor is re-executed.
        def stop(ws, tree, **kwargs):
            if digest(tree) == self.winner:
                raise KeyboardInterrupt
            return evaluate(ws, tree, **kwargs)

        with patch("mosaic.control.evaluate", stop), self.assertRaises(KeyboardInterrupt):
            certify(self.task, self.path, gate, checkpoint="trial", **options)

    def test_reused_donor_disagrees_with_fresh_solution_on_identical_bytes(self):
        flag = self.root / "enabled"
        local = check(f"{A} and P({str(flag)!r}).exists()")
        gate = {**GATE, "checks": {**GATE["checks"], "local": local}}
        child = self.root / "child"
        self.interrupt(gate, refine_to=child)
        flag.touch()
        result = certify(self.task, self.path, gate, resume="trial", refine_to=child)
        self.assertEqual(len(result["checkpoint"]["reused_inputs"]), 2)
        self.assertTrue(all(r["checks"]["local"] is False for r in result["inputs"]))
        self.assertTrue(all(r["passed"] for r in result["confirmations"]))
        self.assertEqual(result["status"], "inconclusive")
        self.assertFalse(result["passed"] or result["new_over_failed_pool"] or result["votes"])
        self.assertNotIn("refinement", result)
        self.assertFalse(child.exists())

    def test_scope_is_bound_but_each_fresh_command_still_runs(self):
        self.interrupt(GATE)
        changed = {**GATE, "isolate": {"local": ["b"]}}
        with patch("mosaic.execution.execute", wraps=execute) as run:
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                certify(self.task, self.path, changed, resume="trial")
            run.assert_not_called()
            result = certify(self.task, self.path, GATE, resume="trial")
        self.assertTrue(result["new_over_failed_pool"])
        self.assertEqual(len(result["confirmations"]), 2)
        progress = result["checkpoint"]
        self.assertEqual(
            progress["reused_inputs"], sorted(s["tree"] for s in self.task.snapshots())
        )
        self.assertEqual(progress["current_test_processes"], 6)
        self.assertEqual(progress["completed_test_processes"], 12)
        self.assertCountEqual(
            [c.args[1] for c in run.call_args_list], list(GATE["checks"].values()) * 3
        )

    def test_distinct_names_can_disagree_and_rejection_keeps_its_scope(self):
        gate = {
            **GATE,
            "checks": {
                "one": GATE["checks"]["integration"],
                "local": check(A),
                "full": check("True"),
            },
            "isolate": {"one": ["a"], "local": ["a"]},
        }
        child = self.root / "refined"
        self.interrupt(gate, refine_to=child)
        result = certify(self.task, self.path, gate, resume="trial", refine_to=child)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(
            result["confirmations"][0]["checks"], {"one": False, "local": True, "full": True}
        )
        with Ledger(child) as revised:
            self.assertEqual(revised.ws.spec["isolate"], {**TASK["isolate"], "gate/one": ["a"]})
            checks = evaluate(revised.ws, revised.tree(self.winner))["checks"]
            self.assertTrue(checks["one"])
            self.assertFalse(checks["gate/one"])
