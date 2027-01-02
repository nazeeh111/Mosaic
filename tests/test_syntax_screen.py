"""A generated fragment that cannot compile must not silence the next experiment."""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

from test_engine import Project

from mosaic.audit import audit
from mosaic.cli import main
from mosaic.control import certify
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.ledger import Ledger
from mosaic.rescue import describe
from mosaic.workspace import digest, git

SUITE = """import unittest
from bounds import clamp

class Limits(unittest.TestCase):
    def test_low(self):
        self.assertEqual(clamp(-3),0)
    def test_inside(self):
        self.assertEqual(clamp(4),4)
    def test_high(self):
        self.assertEqual(clamp(20),10)
"""
BASE = "def clamp(x):\n    return x\n"
WORKER = """from pathlib import Path
import json,sys
card = json.loads(sys.argv[1])["resume"]
assert len(card['missing']) == 1 and card['missing'][0].endswith('test_high')
assert Path('bounds.py').read_text().strip().endswith('return max(x, 0)')
Path('bounds.py').write_text('def clamp(x):\\n    return min(max(x,0),10)\\n')
"""


class Syntax(Project):
    def setUp(self):
        super().setUp()
        self.file = self.repo / "bounds.py"
        self.file.write_text(BASE)
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_bounds.py").write_text(SUITE)
        git(self.repo, "add", "bounds.py", "tests")
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "Bounds",
        )
        self.state_dir = self.root / "clamp"
        self.patches = []
        for i, expr in enumerate(("max(x, 0)", "min(x, 10)", "max(x,", "1 / 0")):
            self.file.write_text(BASE.replace("return x", "return " + expr))
            p = self.root / f"{i}.patch"
            p.write_bytes(git(self.repo, "diff", "--", "bounds.py"))
            self.patches.append(str(p))
        self.file.write_text(BASE)

    def command(self, *args, code=0):
        argv = [
            "--state",
            str(self.state_dir),
            "rescue",
            "--repo",
            str(self.repo),
            "--timeout",
            "180",
            "--json",
            *args,
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            actual = main(argv)
        self.assertEqual(actual, code, err.getvalue() or out.getvalue()[:700])
        self.assertEqual(self.file.read_text(), BASE)
        return json.loads(out.getvalue())

    def test_valid_input_survives_invalid_partial_edit(self):
        r = self.command(self.patches[0], code=1)
        self.assertEqual(len(r["missing"]), 1)
        self.assertEqual(r["scope"], "observed")
        self.assertEqual(r["syntax_skips"], 2)
        self.assertIn("did not compile", describe(r))
        self.assertEqual(r["attempts"], 0)
        file = Path(r["report"])
        original = json.loads(file.read_bytes())
        self.assertFalse(original["invalid_observations"])
        self.assertFalse(original["exhaustive"])
        with Ledger(self.state_dir) as log:
            self.assertTrue(audit(log, file)["decision_replay"])
            self.assertEqual(log.db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0], 4)
            changed = json.loads(file.read_bytes())
            changed["syntax_screen"]["skipped"][0]["path"] = "wrong.py"
            dest = file.parent.parent / digest(changed)[:20]
            dest.mkdir()
            (dest / "report.json").write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "syntax decisions"):
                audit(log, dest / "report.json")

    def test_default_budget_reaches_conditional_stage(self):
        r = self.command(*self.patches[:2], "--by-call")
        self.assertEqual(r["status"], "recovered")
        self.assertGreater(r["syntax_skips"], 0)
        with Ledger(self.state_dir) as log:
            self.assertTrue(audit(log, Path(r["search_report"]))["decision_replay"])
            gate = {
                "version": 1,
                "paths": ["bounds.py"],
                "goal": "Validate both bounds",
                "checks": {
                    "grid": [
                        "{python}",
                        "-B",
                        "-c",
                        "from bounds import clamp; assert all(clamp(x)==(0 if x<0 else x if x<=10 else 10) for x in range(-500,501))",
                    ]
                },
            }
            receipt = certify(log, r["report"], gate)
            self.assertTrue(receipt["new_over_failed_pool"])
            self.assertEqual(len(receipt["confirmations"]), 2)

    def test_default_budget_reaches_authorized_worker(self):
        result = self.command(
            self.patches[0], "--then", sys.executable, "-B", "-c", WORKER, "{task}"
        )
        self.assertIn("patch", result)
        self.assertEqual(result["team"]["invocation"]["launches"], 1)

    def test_malformed_submission_and_real_exception_still_stop(self):
        for i in (2, 3):
            self.state_dir = self.root / f"broken{i}"
            r = self.command(self.patches[i], code=2)
            self.assertEqual(r["status"], "inconclusive")
            self.assertNotIn("next", r)
            self.assertTrue(json.loads(Path(r["report"]).read_bytes())["invalid_observations"])

    def test_generic_checker_can_accept_arbitrary_source_text(self):
        space = Space({"a.py": BASE}, [{"a.py": BASE.replace("return x", "return max(x, 0)")}])

        def measure(tree, role):
            return {"passed": int(role == "search")}

        result = solve(space, ["any"], measure, budget=2)
        self.assertEqual(result["status"], "recovered")
        self.assertNotIn("syntax_screen", result)

    def test_live_worker_receives_a_confirmed_partial_improvement(self):
        from mosaic.execution import capture

        self.command(self.patches[0], "--budget", "0", code=1)
        response = self.root / "reply.json"
        command = [
            sys.executable,
            "-B",
            "-c",
            f"""
import json,sys,subprocess
from pathlib import Path
sys.path.insert(0,{str(Path.cwd())!r})
from mosaic.feedback import probe
reply=probe('current-base')
Path({str(response)!r}).write_text(json.dumps(reply))
subprocess.run(['git','apply','--check',reply['patch']['path']],check=True)
""",
        ]
        with Ledger(self.state_dir) as log:
            outcome = capture(log, "observer", command, feedback=1, timeout=300, interval=360)
            self.assertEqual(outcome["exit"], 0)
            reply = json.loads(response.read_bytes())
            self.assertEqual(reply["best"]["confirmed"], 2)
            self.assertEqual(reply["best"]["lost"], [])
            self.assertEqual([t.split(".")[-1] for t in reply["best"]["gained"]], ["test_low"])
            self.assertEqual([t.split(".")[-1] for t in reply["best"]["missing"]], ["test_high"])
            path = log.state / "results" / reply["report"] / "report.json"
            self.assertTrue(audit(log, path)["decision_replay"])
            self.assertEqual(len(json.loads(path.read_bytes())["syntax_screen"]["skipped"]), 2)
