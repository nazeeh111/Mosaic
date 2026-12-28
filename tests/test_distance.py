import json
import tempfile
import unittest
from pathlib import Path

from mosaic.audit import audit
from mosaic.control import certify, reproduce
from mosaic.distance import propose, vector
from mosaic.edits import Space
from mosaic.engine import recover, solve
from mosaic.ledger import Ledger
from mosaic.workspace import canonical, digest, git, validate_spec

BASE = {"weights": "0 0 0 0\n"}
DONORS = [{"weights": row + "\n"} for row in ("1 0 0 0", "0 1 0 0", "0 0 1 0", "0 0 0 1")]
PROGRAM = """from pathlib import Path
import json
row = Path('weights').read_text()
amount = sum(int(v)*w for v,w in zip(row.split(), [1,-2,8,6]))
print(json.dumps({"checks":{"score":amount==14},"distance":{"score":abs(14-amount)}}))
"""
SPEC = {
    "version": 1,
    "goal": "Reach fourteen.",
    "paths": ["weights"],
    "probe": {"argv": ["{python}", "measurement.py"], "names": ["score"], "distance": True},
}


class PairedDistance(unittest.TestCase):
    def test_clip_gains_at_the_remaining_error(self):
        space = Space(BASE, DONORS)
        rows = {0: 0, 1: 0, 2: 0, 4: 0, 8: 0}
        # A one-unit gain on the first output of the anchor is the most
        # another step can achieve there. Its high cost elsewhere matters.
        d = {0: [100, 100], 1: [1, 9], 2: [0, 115], 4: [102, 90], 8: [120, 140]}
        step, why = propose(space, rows, d, set(rows))
        self.assertEqual(step, 5)
        self.assertEqual((why["gain"], why["damage"]), (9, 2))
        self.assertEqual(why["anchor"], 1)

    def test_zero_distance_never_supplies_a_verdict(self):
        s = Space(BASE, DONORS)

        def trial(tree, role):
            return {"passed": 0, "distance": [0]}

        plan = solve(s, ["x"], trial, distance=True, budget=15)
        self.assertIsNone(plan["winner"])
        self.assertEqual(plan["status"], "exhausted")
        self.assertEqual(plan["residual"]["missing"], ["x"])

    def test_hint_shape_and_legacy_contract(self):
        for item in [
            False,
            None,
            {},
            {"a": -1},
            {"a": 3.0},
            {"a": True},
            {"a": 10001},
            {"a": 3, "b": 0},
        ]:
            self.assertIsNone(vector(item, ["a"], {"a": False}))
        self.assertEqual(vector({"a": 60}, ["a"], {"a": True}), [0])
        self.assertEqual(vector({"a": 2}, ["a"], {"a": False}), [2])
        with self.assertRaises(ValueError):
            validate_spec({**SPEC, "probe": {**SPEC["probe"], "distance": 1}})
        self.assertEqual(validate_spec(SPEC), ["score"])

    def test_no_signal_falls_back_to_the_same_adaptive_decision(self):
        s = Space(BASE, DONORS)

        def trial(tree, role):
            return {"passed": 0}

        plain = solve(s, ["a"], trial, budget=1)
        fallback = solve(s, ["a"], trial, budget=1, distance=True)
        self.assertEqual(plain["trace"], fallback["trace"])

    def test_real_probe_audit_confirm_and_reproduce(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "weights").write_text(BASE["weights"])
        (root / "measurement.py").write_text(PROGRAM)
        git(root, "init", "-q")
        git(root, "add", ".")
        git(
            root, "-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-qm", "base"
        )
        ledger = self.enterContext(Ledger(root / ".mosaic", root, SPEC))
        for i, t in enumerate(DONORS):
            ledger.record(str(i), "terminal", t)
        miss, out = recover(ledger, budget=0)
        self.assertEqual(miss["status"], "budget")
        self.assertEqual(reproduce(ledger, out / "next.json")["missing"], ["score"])
        plan, out = recover(ledger, budget=1, reuse=True)
        self.assertEqual(plan["cost"]["distance_queries"], 1)
        self.assertEqual(plan["trace"][-1]["decision"]["gain"], 6)
        self.assertEqual(plan["trace"][-1]["decision"]["arm"], "distance")
        self.assertEqual(plan["winner"], 12)
        self.assertTrue(plan["new_over_failed_pool"])
        self.assertTrue(audit(ledger, out / "report.json")["decision_replay"])
        gate = {
            "version": 1,
            "goal": "fresh",
            "paths": ["weights"],
            "checks": {
                "exact": [
                    "{python}",
                    "-c",
                    "import pathlib; exit(int(pathlib.Path('weights').read_text().split()!=list('0011')))",
                ]
            },
        }
        self.assertTrue(certify(ledger, out / "report.json", gate)["new_over_failed_pool"])
        fake = json.loads((out / "report.json").read_text())
        fake["trace"][0]["distance"] = [99]
        bad = out.parent / digest(fake)[:20]
        bad.mkdir()
        (bad / "report.json").write_text(canonical(fake))
        with self.assertRaisesRegex(ValueError, "distance hint"):
            audit(ledger, bad / "report.json")
        self.assertEqual(git(root, "diff"), b"")
