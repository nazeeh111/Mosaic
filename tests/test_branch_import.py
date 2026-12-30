"""Git first-parent history is an input artifact, never an instruction stream."""

import json
from unittest.mock import patch

from test_engine import Project, tree

from mosaic.adapters import import_branch
from mosaic.audit import audit
from mosaic.cli import main
from mosaic.engine import recover
from mosaic.workspace import digest, git


class BranchTests(Project):
    def commit(self, state):
        (self.repo / "code_under_test.py").write_text(state["code_under_test.py"])
        git(self.repo, "add", "--", "code_under_test.py")
        return self.finish()

    def finish(self):
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "do not archive this remark",
        )
        return git(self.repo, "rev-parse", "HEAD").decode().strip()

    def test_reverted_intermediate_and_dirty_tree(self):
        first = self.commit(tree(1))
        (self.repo / "check.py").write_text("raise SystemExit(9)")
        git(self.repo, "add", "--", "check.py")
        unrelated = self.finish()
        tip = self.commit(tree())
        current = self.repo / "code_under_test.py"
        current.write_text("dirty input\n")
        self.log.record("other", "terminal", tree(0, 2))
        with patch("mosaic.cli.emit") as output:
            self.assertEqual(
                main(
                    [
                        "--state",
                        str(self.state),
                        "ingest",
                        "worker",
                        "--branch",
                        "HEAD",
                        "--usd",
                        "0.53",
                    ]
                ),
                0,
            )
        summary = output.call_args.args[0]
        self.assertEqual(summary["commits"], [first, unrelated, tip])
        self.assertEqual(summary["terminal"], digest(tree()))
        self.assertNotIn("do not archive", json.dumps(summary))
        rows = self.log.snapshots()
        self.assertEqual(
            [r["tree"] for r in rows[1:]], [digest(tree(1)), digest(tree(1)), digest(tree())]
        )
        self.assertEqual(rows[-1]["label"], "terminal")
        report, dest = recover(self.log, budget=1)
        self.assertTrue(report["new_over_failed_pool"])
        self.assertTrue(report["cross_run_required"])
        self.assertEqual(report["cost"]["recorded_agent_usd"], 0.53)
        self.assertIsNone(report["cost"]["agent_elapsed_seconds"])
        self.assertTrue(audit(self.log, dest / "report.json")["consistent"])
        self.assertEqual(current.read_text(), "dirty input\n")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD").decode().strip(), tip)
        with self.assertRaisesRegex(ValueError, "already recorded"):
            import_branch(self.log, "worker", tip)
        self.assertEqual(self.log.snapshots(), rows)

    def test_unrelated_blobs_are_excluded_before_loading(self):
        self.commit(tree(1))
        (self.repo / "not_in_task.bin").write_bytes(b"\0" * 2_000_001)
        (self.repo / "other.py").symlink_to("check.py")
        git(self.repo, "add", "--", "not_in_task.bin", "other.py")
        tip = self.finish()
        from mosaic.workspace import read_blobs

        with patch("mosaic.history.read_blobs", wraps=read_blobs) as reader:
            result = import_branch(self.log, "worker", tip)
        self.assertEqual(result["terminal"], digest(tree(1)))
        self.assertEqual(len(reader.call_args.args[1]), 1)
        self.assertEqual(len(self.log.snapshots()), 2)

    def test_file_replaced_by_directory_fails_before_recording(self):
        source = self.repo / "code_under_test.py"
        source.unlink()
        source.mkdir()
        (source / "nested.py").write_text("pass\n")
        git(self.repo, "add", "--all")
        tip = self.finish()
        with self.assertRaisesRegex(ValueError, "conflicts"):
            import_branch(self.log, "worker", tip)
        self.assertEqual(self.log.snapshots(), [])

    def test_different_base_empty_and_ambiguous_sources(self):
        with self.assertRaisesRegex(ValueError, "newer"):
            import_branch(self.log, "empty", "HEAD")
        with self.assertRaises(ValueError):
            import_branch(self.log, "missing", "--all")
        self.commit(tree(1))
        later = self.create(self.root / "later", self.ws.spec)
        with self.assertRaisesRegex(ValueError, "first-parent"):
            import_branch(later, "back", self.ws.revision)
        self.assertEqual(later.runs(), [])
        self.assertEqual(later.snapshots(), [])
        self.assertEqual(self.log.runs(), [])

    def test_late_invalid_path_leaves_no_partial_import(self):
        self.commit(tree(1))
        path = self.repo / "code_under_test.py"
        path.unlink()
        path.symlink_to("check.py")
        git(self.repo, "add", "--", "code_under_test.py")
        self.finish()
        with self.assertRaisesRegex(ValueError, "symlink"):
            import_branch(self.log, "trial", "HEAD")
        self.assertFalse(self.log.runs() or self.log.snapshots())
        self.assertEqual(self.log.db.execute("SELECT COUNT(*) FROM trees").fetchone()[0], 0)
