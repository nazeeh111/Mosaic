"""Exercise the shortest public workflow with real patches and a reverted Git history."""

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from mosaic.cli import main
from mosaic.ledger import Ledger
from mosaic.rescue import describe, prepare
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

    def test_select_sources_from_a_mixed_patch_branch_and_worktree(self):
        # The supplied test must never be installed even when its entire
        # directory exists in the base. Each source comes from a different input.
        def write(name):
            (self.repo / name).write_text(
                "value = 1\n" + ("extra = 0\n" if name == "gamma.py" else "")
            )

        case = self.repo / "tests/test_contract.py"
        original = case.read_bytes()
        case.write_text("raise RuntimeError('replaced test')\n")
        write("alpha.py")
        mixed = self.root / "mixed.patch"
        mixed.write_bytes(git(self.repo, "diff"))
        self.assertIn("committed test", self.cmd(str(mixed), code=2))
        (self.repo / "alpha.py").write_text("value = 0\n")
        write("beta.py")
        self.commit()
        branch = resolve(self.repo, "HEAD")
        git(self.repo, "switch", "-q", "--detach", self.revision)
        self.assertEqual(case.read_bytes(), original)
        case.write_text("raise RuntimeError('dirty test')\n")
        write("gamma.py")
        git(self.repo, "add", "--", "gamma.py", "tests/test_contract.py")
        case.write_text("raise RuntimeError('second dirty test')\n")
        inputs = [
            str(mixed),
            "--branch",
            branch,
            "--worktree",
            str(self.repo),
            "--only",
            "alpha.py",
            "--only",
            "beta.py",
            "--only",
            "gamma.py",
        ]
        before = (case.read_bytes(), (self.repo / ".git/index").read_bytes())
        result = self.cmd(*inputs)
        self.assertTrue(result["selected_paths_only"] and result["new_over_failed_pool"])
        self.assertIn("selected files", describe(result))
        self.assertEqual(result["paths"], ["alpha.py", "beta.py", "gamma.py"])
        self.assertIn("staged", result["worktrees"][0])
        self.assertNotIn("working", result["worktrees"][0])
        self.assertEqual(result["status"], "recovered")
        self.assertNotIn(b"test_contract", Path(result["patch"]).read_bytes())
        with Ledger(self.state) as log:
            self.assertTrue(all(r["run"].startswith("selected-") for r in log.snapshots()))
        self.assertEqual(self.cmd(*inputs)["added"], 0)
        self.assertEqual(before, (case.read_bytes(), (self.repo / ".git/index").read_bytes()))
        self.assertIn("different task", self.cmd(self.patches[0], code=2))

    def test_file_selection_is_literal_and_cannot_include_tests_or_rename(self):
        for forbidden in (
            "*.py",
            "alpha?.py",
            "../beta.py",
            "tests/test_contract.py",
            "pytest.ini",
        ):
            with self.subTest(path=forbidden):
                self.cmd(self.patches[0], "--only", forbidden, code=2)
        self.assertIn("unchanged", self.cmd(self.patches[0], "--only", "beta.py", code=2))
        source = self.root / "rename.patch"
        source.write_text(
            "diff --git a/alpha.py b/other.py\nsimilarity index 100%\nrename from alpha.py\nrename to other.py\n"
        )
        self.assertIn("--no-renames", self.cmd(str(source), "--only", "other.py", code=2))
        self.assertFalse((self.state / "mosaic.sqlite3").exists())

    def test_rescue_never_starts_a_worker_after_a_repair(self):
        token = self.root / "unexpected"
        args = [
            "--then",
            sys.executable,
            "-c",
            f"from pathlib import Path;Path({str(token)!r}).touch()",
        ]
        result = self.cmd(*self.patches, "--budget", "1", *args)
        self.assertEqual(result["status"], "recovered")
        self.assertFalse(token.exists())
        self.assertEqual(result["team"]["invocation"]["launches"], 0)
        self.assertEqual(result["test_processes"], 1 + result["cost"]["test_processes"])
        self.assertEqual(result["team"]["invocation"]["agent_usd"], 0)

    def test_one_explicit_worker_receives_the_measured_gap_and_can_fail(self):
        mark = self.root / "stamp"
        worker = f"""import json,sys
from pathlib import Path
task=json.loads(sys.argv[1])
assert len(task["resume"]["missing"])==2
assert Path("alpha.py").read_text()=="value = 1\\n"
assert Path("beta.py").read_text()=="value = 1\\n"
Path({str(mark)!r}).open("x").write("used")
Path("gamma.py").write_text("value = 1\\nextra = 0\\n")
raise SystemExit(13)
"""
        args = [
            *self.patches[:2],
            "--path",
            "gamma.py",
            "--then",
            sys.executable,
            "-B",
            "-c",
            worker,
            "{task}",
        ]
        answer = self.cmd(*args)
        self.assertEqual(answer["status"], "selected")
        self.assertEqual(mark.read_text(), "used")
        self.assertIn("unpriced", describe(answer))
        self.assertEqual(answer["team"]["history"][0]["exit"], 13)
        charge = answer["team"]["invocation"]
        self.assertEqual(charge["launches"], 1)
        self.assertIsNone(charge["agent_usd"])
        self.assertEqual(charge["stages"]["handoff"]["test_processes"], 1)
        self.assertEqual(charge["stages"]["feedback"]["test_processes"], 0)
        self.assertTrue(charge["test_cost_complete"])
        self.assertEqual(charge["recovery_model_calls"], 0)
        with Ledger(self.state) as log:
            records = [json.loads(r[0]) for r in log.db.execute("SELECT record FROM evidence")]
        self.assertEqual(answer["test_processes"], 1 + sum(len(x["commands"]) for x in records))
        self.assertAlmostEqual(charge["test_wall_seconds"], sum(r["elapsed"] for r in records))
        self.assertEqual((self.repo / "alpha.py").read_text(), "value = 0\n")
        again = self.cmd(*args)
        self.assertEqual(again["team"]["invocation"]["launches"], 0)
        self.assertEqual(len(again["team"]["history"]), 1)

    def test_plan_starts_from_scratch_and_remembers_authorized_failures(self):
        marker = self.root / "new-call"
        script = f"""import sys,json
from pathlib import Path
task=json.loads(sys.argv[1])
assert len(task["resume"]["missing"])==4
with Path({str(marker)!r}).open('a') as f:f.write('x')
Path("alpha.py").write_text("value = 1\\n")
raise SystemExit(4)
"""
        plan = self.root / "team.json"
        plan.write_text(
            json.dumps(
                {
                    "reserve_usd": 1,
                    "search_budget": 1,
                    "agents": [
                        {
                            "name": "invited",
                            "argv": [sys.executable, "-B", "-c", script, "{task}"],
                            "timeout": 180,
                            "limit": 1,
                            "reserve_usd": 0.25,
                            "usd": 0.12,
                        }
                    ],
                }
            )
        )
        args = ["--path", "alpha.py", "--path", "beta.py", "--plan", str(plan)]
        first = self.cmd(*args, code=1)
        self.assertEqual(marker.read_text(), "x")
        self.assertEqual(first["team"]["invocation"]["agent_usd"], 0.12)
        self.assertEqual(first["team"]["history"][0]["exit"], 4)
        self.assertEqual(first["team"]["reserved_usd"], 0.25)
        again = self.cmd(*args, "--budget", "3", code=1)
        self.assertEqual(marker.read_text(), "x")
        self.assertEqual(again["team"]["invocation"]["launches"], 0)
        self.assertEqual(again["team"]["reserved_usd"], 0.25)
        self.assertEqual(again["team"]["calls"], {"invited": 1})
        self.assertTrue(Path(again["next"]).exists())

    def test_preflight_stops_unintended_agent_execution(self):
        self.assertIn(
            "fully check", self.cmd(*self.patches, "--quick", "--then", "not-run", code=2)
        )
        self.assertIn("worker command", self.cmd(*self.patches, "--then", code=2))
        self.assertIn(
            "test runner", self.cmd("--path", "tests/test_contract.py", "--then", "not-run", code=2)
        )
        self.assertFalse(self.state.exists())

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

    def test_two_live_worktrees_staged_revert_and_uncommitted_changes(self):
        repos = [self.root / f"agent {i}" for i in range(2)]
        first, second = repos
        for work in repos:
            git(self.repo, "worktree", "add", "-q", "--detach", str(work), self.revision)
        (first / "alpha.py").write_text("value = 1\n")
        git(first, "add", "alpha.py")
        (first / "alpha.py").write_text("value = 0\n")
        (first / "ignored.py").write_text("not an input\n")
        (second / "gamma.py").write_text("value = 1\nextra = 0\n")
        git(second, "add", "gamma.py")
        git(
            second,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=t@localhost",
            "commit",
            "-qm",
            "one change",
        )
        (second / "beta.py").write_text("value = 1\n")

        def before():
            return [
                (
                    resolve(w, "HEAD"),
                    Path(
                        git(w, "rev-parse", "--path-format=absolute", "--git-path", "index")
                        .decode()
                        .strip()
                    ).read_bytes(),
                    {p.name: p.read_bytes() for p in w.glob("*.py")},
                )
                for w in [self.repo, *repos]
            ]

        original = before()
        args = ["--worktree", str(first), "--worktree", str(second)]
        result = self.cmd(*args, "--budget", "6")
        self.assertTrue(result["audited"] and result["new_over_failed_pool"])
        self.assertEqual(result["paths"], ["alpha.py", "beta.py", "gamma.py"])
        self.assertEqual(result["snapshots"], 4)
        self.assertIn("staged", result["worktrees"][0])
        self.assertIn("working", result["worktrees"][1])
        self.assertEqual(result["worktrees"][1]["commits"], 1)
        self.assertIn("Worktree 1 · staged, working", describe(result))
        with Ledger(self.state) as log:
            rows = log.snapshots()
            self.assertEqual([r["label"][:4] for r in rows], ["stag", "work", "git-", "work"])
            report = json.loads(Path(result["report"]).read_text())
            self.assertTrue(report["cross_run_required"])
            self.assertEqual(log.tree(rows[0]["tree"])["alpha.py"], "value = 1\n")
            self.assertEqual(log.tree(rows[1]["tree"]), log.ws.base)
        self.assertEqual(self.cmd(*args, "--budget", "0")["added"], 0)
        self.assertEqual(before(), original)
        # A worker can disappear from this call or revert its work. The same
        # scope still contains all earlier measurements.
        resumed = self.cmd("--worktree", str(second), "--budget", "0")
        self.assertEqual(resumed["added"], 0)
        self.assertEqual(Path(result["patch"]).read_bytes(), Path(resumed["patch"]).read_bytes())
        self.assertEqual(before(), original)

    def test_worktree_detects_overlap_and_does_not_follow_links(self):
        from unittest.mock import patch

        from mosaic.workspace import read_tree

        (self.repo / "alpha.py").write_text("value = 1\n")
        path = self.repo / "alpha.py"

        def intervene(repo, paths):
            contents = read_tree(repo, paths)
            path.write_text("value = 2\n")
            return contents

        with patch("mosaic.worktrees.read_tree", side_effect=intervene):
            self.assertIn("changed during capture", self.cmd("--worktree", str(self.repo), code=2))
        self.assertFalse(self.state.exists())
        path.unlink()
        path.symlink_to("beta.py")
        self.assertIn("regular file", self.cmd("--worktree", str(self.repo), code=2))
        self.assertFalse(self.state.exists())

    def test_metadata_only_changes_do_not_count_or_update_the_index(self):
        from mosaic.worktrees import Worktree

        git(self.repo, "config", "diff.autoRefreshIndex", "false")
        original = self.repo / ".git/index"
        before = (original.read_bytes(), original.stat().st_mtime_ns)
        test = self.repo / "tests/test_contract.py"
        test.write_bytes(test.read_bytes())
        (self.repo / "beta.py").write_text("value = 7\n")
        view = Worktree.inspect(self.repo, self.revision)
        self.assertEqual(view.paths(), {"beta.py"})
        self.assertEqual(before, (original.read_bytes(), original.stat().st_mtime_ns))

    def test_dirty_tests_and_nested_directories_cannot_expand_scope(self):
        path = self.repo / "tests/test_contract.py"
        path.write_text("raise SystemExit(0)")
        self.assertIn("committed test", self.cmd("--worktree", str(self.repo), code=2))
        self.assertIn("top-level", self.cmd("--worktree", str(self.repo / "tests"), code=2))
        self.assertFalse(self.state.exists())

    def test_first_parent_deltas_match_exact_trees(self):
        git(self.repo, "switch", "-qc", "side")
        new = self.repo / "mód ule.py"
        new.write_bytes(b"n = 7\r\n")
        self.commit()
        git(self.repo, "switch", "-qc", "attempt", self.revision)
        first = self.repo / "alpha.py"
        first.write_text("value = 1\n")
        self.commit()
        identity = ["-c", "user.name=Test", "-c", "user.email=test@localhost"]
        git(self.repo, *identity, "merge", "--no-ff", "-qm", "import", "side")
        git(self.repo, *identity, "commit", "--allow-empty", "-qm", "checkpoint")
        git(self.repo, "mv", new.name, "again.py")
        self.commit()
        first.unlink()
        self.commit()
        tip = resolve(self.repo, "HEAD")
        paths, snaps = prepare(self.repo, self.revision, [], ["attempt", "side"], "tests", None)
        self.assertEqual(paths, sorted(["again.py", "alpha.py", new.name]))
        self.assertEqual(len(snaps), 6)
        self.assertTrue(all(s[0] == "branch-" + tip for s in snaps[:5]))
        self.assertEqual(snaps[1][2], snaps[2][2])
        self.assertNotEqual(snaps[1][1], snaps[2][1])
        self.assertEqual(snaps[3][2][new.name], None)
        self.assertEqual(snaps[3][2]["again.py"], "n = 7\r\n")
        self.assertIsNone(snaps[4][2]["alpha.py"])
        self.assertEqual(snaps[-1][2]["alpha.py"], "value = 0\n")
        for _, label, tree, _ in snaps:
            commit = label.removeprefix("git-")
            files = (
                git(self.repo, "ls-tree", "-r", "--name-only", "-z", commit).decode().split("\0")
            )
            self.assertEqual(
                tree,
                {
                    p: git(self.repo, "show", commit + ":" + p).decode() if p in files else None
                    for p in paths
                },
            )

    def test_a_reverted_invalid_step_blocks_the_entire_import(self):
        source = self.repo / "alpha.py"
        source.write_bytes(b"x\0y")
        self.commit()
        source.write_text("value = 1\n")
        self.commit()
        self.assertIn("UTF-8", self.cmd("--base", self.revision, "--branch", "HEAD", code=2))
        self.assertFalse(self.state.exists())

    def test_history_rejects_nonregular_and_large_files(self):
        git(self.repo, "switch", "-qc", "oversize")
        (self.repo / "data").write_bytes(b"a" * 2_000_001)
        self.commit()
        self.assertIn("2 MB", self.cmd("--base", self.revision, "--branch", "oversize", code=2))
        git(self.repo, "switch", "-qc", "links", self.revision)
        (self.repo / "alias.py").symlink_to("alpha.py")
        self.commit()
        self.assertIn(
            "unsupported Git entry", self.cmd("--base", self.revision, "--branch", "links", code=2)
        )
        self.assertFalse(self.state.exists())

    def test_deletion_only_needs_no_new_blob(self):
        (self.repo / "beta.py").unlink()
        self.commit()
        paths, snaps = prepare(self.repo, self.revision, [], ["HEAD"], "tests", None)
        self.assertEqual(paths, ["beta.py"])
        self.assertEqual(snaps[0][2], {"beta.py": None})

    def test_quick_then_complete_without_losing_the_proposal(self):
        first = self.cmd(*self.patches, "--quick", "--budget", "1")
        self.assertEqual((first["status"], first["first_hit"]), ("recovered", 1))
        self.assertEqual(first["cost"]["test_processes"], 4)
        self.assertEqual(first["cost"]["unmeasured_history"], 3)
        self.assertEqual(first["cost"]["history_programs"], 3)
        self.assertFalse(first["new_over_failed_pool"])
        self.assertIn("without --quick", describe(first))
        full = self.cmd(*self.patches, "--budget", "0")
        self.assertTrue(full["new_over_failed_pool"])
        self.assertEqual(full["cost"]["retained_trials"], 1)
        self.assertEqual(Path(full["patch"]).read_bytes(), Path(first["patch"]).read_bytes())

    def test_quick_miss_retains_scope_and_executes_again(self):
        result = self.cmd(*self.patches, "--quick", "--budget", "0", code=1)
        self.assertEqual(result["cost"]["unmeasured_history"], 3)
        self.assertEqual(result["checks"], 4)
        self.assertEqual(result["cost"]["test_processes"], 3)
        self.assertTrue(Path(result["next"]).is_file())
        self.assertEqual(self.cmd(*self.patches, "--quick", "--budget", "1")["status"], "recovered")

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
