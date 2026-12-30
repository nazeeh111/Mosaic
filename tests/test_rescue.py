"""Exercise the shortest public workflow with real patches and a reverted Git history."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

from mosaic.cli import main
from mosaic.ledger import Ledger
from mosaic.rescue import describe
from mosaic.workspace import git, resolve

SUITE = """import unittest
import alpha, beta, gamma

class Contract(unittest.TestCase):
    def test_start(self):
        self.assertEqual(alpha.value, 1)
    def test_end(self):
        self.assertEqual(beta.value, 1)
    def test_third(self):
        self.assertEqual((gamma.value,gamma.extra), (1,0))
    def test_together(self):
        self.assertEqual(alpha.value + beta.value + gamma.value - gamma.extra,3)
"""


class Rescue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.repo = self.root / "attempts with spaces"
        self.repo.mkdir()
        self.state = self.root / "state"
        git(self.repo, "init", "-q")
        (self.repo / "tests").mkdir()
        (self.repo / "tests/test_contract.py").write_text(SUITE)
        self.patches = []
        for file in ("alpha.py", "beta.py", "gamma.py"):
            (self.repo / file).write_text(
                "value = 0\n" + ("extra = 0\n" if file == "gamma.py" else "")
            )
        self.commit()
        self.revision = resolve(self.repo, "HEAD")
        for file in ("alpha.py", "beta.py", "gamma.py"):
            path = self.repo / file
            origin = path.read_bytes()
            path.write_bytes(origin.replace(b"0", b"1"))
            change = self.root / (file + ".patch")
            change.write_bytes(git(self.repo, "diff", "--", file))
            self.patches.append(str(change))
            path.write_bytes(origin)

    def commit(self):
        git(self.repo, "add", "--all")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=local@localhost",
            "commit",
            "-qm",
            "fixture",
        )

    def cmd(self, *args, code=0):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = main(
                [
                    "--state",
                    str(self.state),
                    "rescue",
                    "--json",
                    "--repo",
                    str(self.repo),
                    "--timeout",
                    "120",
                    *args,
                ]
            )
        self.assertEqual(got, code, err.getvalue() + out.getvalue()[:220])
        return err.getvalue() if code == 2 else json.loads(out.getvalue())

    def test_patches_then_resume_with_no_new_work(self):
        untouched = self.repo / "alpha.py"
        untouched.write_text("dirty = True\n")
        first = self.cmd(*self.patches, "--budget", "1")
        self.assertEqual(first["status"], "recovered")
        self.assertTrue(first["audited"])
        self.assertIn("git apply --stat", describe(first))
        self.assertEqual((first["checks"], first["added"], first["attempts"]), (4, 3, 1))
        with Ledger(self.state) as ledger:
            answer = ledger.ws.apply(Path(first["patch"]).read_bytes())
            self.assertEqual(answer["gamma.py"], "value = 1\nextra = 0\n")
            self.assertEqual(ledger.ws.repo, self.repo)
        again = self.cmd(*self.patches, "--budget", "0")
        self.assertEqual((again["added"], again["snapshots"], again["attempts"]), (0, 3, 0))
        self.assertEqual(Path(again["patch"]).read_bytes(), Path(first["patch"]).read_bytes())
        self.assertGreater(again["cost"]["cache_hits"], 0)
        self.assertEqual(untouched.read_text(), "dirty = True\n")

    def test_fully_reverted_branch_including_intermediate_snapshot(self):
        file = self.repo / "alpha.py"
        file.write_text("value = 1\n")
        self.commit()
        fixed = resolve(self.repo, "HEAD")
        file.write_text("value = 0\n")
        self.commit()
        tip = resolve(self.repo, "HEAD")
        result = self.cmd(
            "--base", self.revision, "--branch", tip, *self.patches[1:], "--budget", "1"
        )
        self.assertEqual(result["added"], 4)
        with Ledger(self.state) as ledger:
            labels = [s["label"] for s in ledger.snapshots()]
            self.assertIn("git-" + fixed, labels)
            self.assertIn("git-" + tip, labels)

    def test_record_batch_preserves_closed_runs_and_rolls_back(self):
        from test_engine import SPEC, tree

        with Ledger(self.state, self.repo, SPEC) as log:
            log.start_run("already-finished", "local", None)
            log.finish_run("already-finished", {"status": "done"})
            before = log.snapshots()
            with self.assertRaisesRegex(ValueError, "closed"):
                log.record_many(
                    [("first", "ok", tree(), None), ("already-finished", "again", tree(), None)]
                )
            self.assertEqual(before, log.snapshots())

    def test_missing_files_or_branches_need_no_initialization(self):
        self.assertIn("patch file", self.cmd(code=2))
        self.assertFalse(self.state.exists())

    def test_failing_card_and_unchanged_scope(self):
        failed = self.cmd(*self.patches[:2], "--budget", "1", code=1)
        self.assertIn("reproduce", describe(failed))
        self.assertTrue(Path(failed["next"]).is_file())
        self.assertTrue(any("third" in x for x in failed["missing"]))
        failure = self.cmd(*self.patches, "--budget", "1", code=2)
        self.assertIn("fresh directory", failure)
        with Ledger(self.state) as ledger:
            self.assertEqual(len(ledger.snapshots()), 2)

    def test_malformed_and_test_edits_leave_no_partial_state(self):
        invalid = self.root / "bad.patch"
        invalid.write_text("not a patch")
        self.cmd(*self.patches, str(invalid), code=2)
        self.assertFalse(self.state.exists())
        test = self.repo / "tests/test_contract.py"
        test.write_text("pass\n")
        invalid.write_bytes(git(self.repo, "diff", "--", "tests"))
        self.assertIn("fixed", self.cmd(*self.patches, str(invalid), code=2))
        self.assertFalse(self.state.exists())

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "optional pytest adapter")
    def test_pytest(self):
        result = self.cmd(*self.patches, "--runner", "pytest", "--budget", "1")
        self.assertEqual(result["checks"], 4)
        self.assertTrue(result["audited"])
