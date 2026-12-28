from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from mosaic.engine import recover, verify
from mosaic.execution import capture, evaluate
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git, read_tree, validate_spec

PROBE = """import json
from code_under_test import f
x,y,z=f()
print(json.dumps(dict(x=x==1,y=y==2,z=z==0)))
"""
SPEC = {
    "version": 1,
    "goal": "Fix the first two coordinates and preserve the third.",
    "paths": ["code_under_test.py"],
    "probe": {"argv": ["{python}", "check.py"], "names": ["x", "y", "z"]},
}


def tree(x=0, y=0, z=0):
    return {"code_under_test.py": f"def f(): return ({x}, {y}, {z})\n"}


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / "source with spaces"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        for path, s in {**tree(), "check.py": PROBE}.items():
            (self.repo / path).write_bytes(s.encode())
        git(self.repo, "add", ".")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "base",
        )
        self.state = self.repo / ".mosaic"
        self.log = self.create(self.state, SPEC)
        self.ws = self.log.ws

    def create(self, path, spec):
        return self.enterContext(Ledger(path, self.repo, spec))


class EngineTests(Project):
    def test_novel_recovery(self):
        self.log.record("a", "final", tree(1, 0, 8))
        self.log.record("b", "final", tree(0, 2, 8))
        dirty = tree(4, 4, 4)["code_under_test.py"]
        (self.repo / "code_under_test.py").write_text(dirty)
        result, out = recover(self.log, budget=5)
        self.assertEqual(result["status"], "recovered")
        self.assertTrue(result["new_over_failed_pool"])
        self.assertTrue(result["cross_run_required"])
        self.assertEqual(result["cost"]["recovery_model_calls"], 0)
        self.assertIsNone(result["cost"]["total_agent_usd"])
        self.assertEqual(self.ws.apply((out / "solution.patch").read_bytes()), tree(1, 2))
        self.assertEqual(dirty, (self.repo / "code_under_test.py").read_text())
        self.assertEqual(len(result["confirmations"]), 2)
        again, _ = recover(self.log, budget=5, reuse=True)
        self.assertEqual(again["tree"], result["tree"])
        self.assertEqual(again["cost"]["test_processes"], 3)

    def test_terminal_failure_preserves_abandoned(self):
        args = [
            sys.executable,
            "-c",
            f"""from pathlib import Path
import time
p=Path('code_under_test.py')
p.write_text({tree(1, 2)["code_under_test.py"]!r})
time.sleep(0.4)
p.write_text({tree(0, 1)["code_under_test.py"]!r})
raise SystemExit(3)
""",
        ]
        r = capture(self.log, "agent", args, interval=0.015, usd=0.12)
        self.assertEqual(r["exit"], 3)
        self.assertEqual(r["terminal"], digest(tree(0, 1)))
        self.assertGreaterEqual(r["samples"], 1)
        result, _ = recover(self.log, budget=0)
        self.assertEqual(result["status"], "selected")
        self.assertFalse(result["new_over_failed_pool"])
        self.assertAlmostEqual(result["cost"]["total_agent_usd"], 0.12)
        with self.assertRaises(ValueError):
            capture(self.log, "agent", args)

    def test_timeout_and_missing_command(self):
        result = capture(
            self.log, "late", [sys.executable, "-c", "import time;time.sleep(10)"], timeout=0.1
        )
        self.assertEqual(result["status"], "timeout")
        self.assertEqual(self.log.snapshots()[0]["label"], "terminal")
        self.assertEqual(capture(self.log, "bad", ["no-such-application-here"])["status"], "error")

    def test_diagnosis_and_resume(self):
        self.log.record("one", "save", tree(1))
        result, out = recover(self.log, budget=0)
        self.assertTrue(result["exhaustive"])
        task = json.loads((out / "next.json").read_text())
        self.assertEqual(task["missing"], ["y"])
        self.assertEqual(task["preserve"], ["x", "z"])
        self.assertEqual(self.ws.apply((out / "witness.patch").read_bytes()), tree(1))
        with Ledger(self.state) as store:
            store.record("second", "save", tree(0, 2))
            r, _ = recover(store, budget=1, reuse=True)
            self.assertTrue(r["new_over_failed_pool"])
            self.assertTrue(r["trace"][1]["cached"])

    def test_truncated(self):
        self.log.record("one", "a", tree(1, 0, 7))
        result, out = recover(self.log, budget=0)
        self.assertEqual(result["status"], "budget")
        self.assertFalse(result["exhaustive"])
        self.assertEqual(result["residual"]["scope"], "observed")
        self.assertFalse((out / "solution.patch").exists())

    def test_exchange_deduplication_and_scope(self):
        other = self.create(self.root / "peer", SPEC)
        self.log.record("local", "checkpoint", tree(1))
        other.record("remote", "checkpoint", tree(0, 2))
        msg = other.export()
        self.log.ingest(msg, "friend")
        self.log.ingest(msg, "friend")
        self.assertEqual(len(self.log.snapshots()), 2)
        self.assertTrue(recover(self.log, budget=1)[0]["cross_run_required"])
        msg["content"]["trees"].clear()
        with self.assertRaises(ValueError):
            self.log.ingest(msg, "friend")
        wrong = self.create(self.root / "other", {**SPEC, "epoch": "2"})
        with self.assertRaises(ValueError):
            wrong.ingest(self.log.export(), "guest")

    def test_malformed_or_incomplete_probe(self):
        for i, code in enumerate(
            [
                "print('{}')",
                'print(\'{"x":1,"y":false,"z":true}\')',
                'print(\'{"x":true,"x":false,"y":false,"z":true}\')',
                "raise SystemExit(1)",
                "from pathlib import Path;Path('code_under_test.py').write_text('changed')",
            ]
        ):
            log = self.create(
                self.root / f"broken{i}",
                {**SPEC, "probe": {"names": ["x", "y", "z"], "argv": ["{python}", "-c", code]}},
            )
            report, out = recover(log)
            self.assertEqual(report["status"], "broken_base")
            recheck = json.loads((out / "recheck.json").read_bytes())
            (problem,) = recheck["programs"]
            self.assertEqual(problem["tree"], digest(log.ws.base))
            self.assertEqual(problem["verify"][-4:], ["--tree", problem["tree"], "--repeat", "2"])
            self.assertIsNone(report["residual"])
            self.assertFalse((out / "next.json").exists())

    def test_single_checks_and_source_isolation(self):
        spec = {k: v for k, v in SPEC.items() if k != "probe"}
        spec["checks"] = {
            "a": ["{python}", "-c", "open('stale','w').close()"],
            "b": ["{python}", "-c", "from pathlib import Path;assert not Path('stale').exists()"],
            "z": ["{python}", "-c", "raise SystemExit(1)"],
        }
        log = self.create(self.root / "s1", spec)
        self.assertEqual(evaluate(log.ws, tree())["passed"], 3)
        self.assertFalse(verify(log, tree())["passed"])

    def test_wrong_paths_and_git_patch(self):
        for bad in (
            "..",
            "../a",
            "/tmp/a",
            "x/.git/config",
            "a//b",
            ".env",
            ".env.foo",
            "x.env",
            "a/./x",
            "x\\b",
        ):
            with self.assertRaises(ValueError):
                validate_spec({**SPEC, "paths": [bad]})
        (self.repo / "code_under_test.py").unlink()
        (self.repo / "code_under_test.py").symlink_to(self.repo / "check.py")
        with self.assertRaises(ValueError):
            read_tree(self.repo, self.ws.base)
        wrong = b"diff --git a/unknown b/unknown\nnew file mode 100644\n--- /dev/null\n+++ b/unknown\n@@ -0,0 +1 @@\n+untracked\n"
        with self.assertRaises(ValueError):
            self.ws.apply(wrong)

    def test_patch_no_newline_empty_files_and_deletions(self):
        ws = self.create(
            self.root / "new", {**SPEC, "paths": ["code_under_test.py", "a space.txt"]}
        ).ws
        for content in ("", "é\r\n😀", "newline\n", "abc\ronly"):
            t = {"code_under_test.py": None, "a space.txt": content}
            self.assertEqual(ws.apply(ws.patch(t)), t)
        t = {"code_under_test.py": "no newline", "a space.txt": None}
        self.assertEqual(ws.apply(ws.patch(t)), t)

    def test_retest_changed_contract_requires_same_commit_and_scope(self):
        self.log.record("a", "first", tree(1))
        revised = self.create(
            self.root / "newchecks", {**SPEC, "goal": "More precise acceptance", "epoch": "b"}
        )
        with self.assertRaises(ValueError):
            revised.ingest(self.log.export(), "v1")
        revised.ingest(self.log.export(), "v1", retest=True)
        self.assertEqual(revised.snapshots()[0]["tree"], digest(tree(1)))
        other = self.create(self.root / "scope", {**SPEC, "paths": [*SPEC["paths"], "another.py"]})
        with self.assertRaises(ValueError):
            other.ingest(self.log.export(), "v1", retest=True)
