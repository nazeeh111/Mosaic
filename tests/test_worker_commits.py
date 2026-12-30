"""Commits on an abandoned private branch can fall entirely between two samples."""

import sys

from test_control import GATE
from test_engine import Project, tree

from mosaic.audit import audit
from mosaic.control import certify
from mosaic.engine import recover
from mosaic.execution import capture
from mosaic.workspace import digest

SCRIPT = """from pathlib import Path
import subprocess
def git(*args):
    subprocess.run(["git", "-c", "user.name=Worker", "-c", "user.email=test@localhost",
                    "-c", "commit.gpgSign=false", *args], check=True)
p = Path("code_under_test.py")
git("switch", "-c", "try")
"""


def change(values):
    return f"""
p.write_text({tree(*values)["code_under_test.py"]!r})
Path("check.py").write_text("raise AssertionError('worker test must stay out of recovery')")
git("add","check.py","code_under_test.py")
git("commit","-qm","attempt")
"""


END = """
git("switch","main")
raise SystemExit(9)
"""


class WorkerCommits(Project):
    def job(self, name, body, **kw):
        return capture(
            self.log, name, [sys.executable, "-c", SCRIPT + body], timeout=120, interval=150, **kw
        )

    def test_recover_two_unobserved_commits_with_final_reversions(self):
        dirty = self.repo / "code_under_test.py"
        dirty.write_text("unrelated edit")
        for name, values in (("alpha", (1, 0, 8)), ("beta", (0, 2, 8))):
            outcome = self.job(name, change(values) + END)
            self.assertEqual(outcome["exit"], 9)
            self.assertEqual(outcome["samples"], 0)
            self.assertEqual(outcome["events"], 0)
            self.assertEqual(outcome["terminal"], digest(tree()))
            self.assertEqual(outcome["git_history"]["captured"], 1)
            self.assertEqual(outcome["git_history"]["skipped"], 0)
            first, last = [s for s in self.log.snapshots() if s["run"] == name]
            self.assertEqual(last["label"], "terminal")
            self.assertRegex(first["label"], r"^git-[0-9a-f]{40,64}$")
            self.assertEqual(self.log.tree(first["tree"]), tree(*values))
        report, out = recover(self.log, budget=5)
        self.assertTrue(report["new_over_failed_pool"])
        self.assertTrue(report["cross_run_required"])
        self.assertEqual(report["tree"], digest(tree(1, 2)))
        self.assertTrue(audit(self.log, out / "report.json")["consistent"])
        self.assertTrue(certify(self.log, out / "report.json", GATE)["new_over_failed_pool"])
        self.assertEqual(dirty.read_text(), "unrelated edit")

    def test_staged_change_survives_a_rewrite_between_samples(self):
        staged = tree(1, 0, 8)
        final = tree(0, 2, 8)
        result = self.job(
            "index",
            f"""
p.write_text({staged["code_under_test.py"]!r})
Path("check.py").write_text("raise SystemExit(2)")
git("add","code_under_test.py","check.py")
p.write_text({final["code_under_test.py"]!r})
raise SystemExit(1)
""",
        )
        self.assertEqual(result["git_history"]["index"], digest(staged))
        self.assertEqual(result["terminal"], digest(final))
        self.assertEqual(result["samples"], 0)
        self.assertEqual([r["label"] for r in self.log.snapshots()], ["staged", "terminal"])
        report, folder = recover(self.log, budget=4)
        self.assertTrue(report["new_over_failed_pool"])
        self.assertFalse(report["cross_run_required"])
        self.assertEqual(report["tree"], digest(tree(1, 2)))
        self.assertTrue(audit(self.log, folder / "report.json")["decision_replay"])

    def test_staged_invalid_or_over_budget_cannot_erase_terminal(self):
        for run, value, status in (
            ("bad", "bad\0data", "unavailable"),
            ("limited", tree(1)["code_under_test.py"], "limit"),
        ):
            commands = f"""
from pathlib import Path
import os, json
folder=Path(".mosaic/events")
(folder/"one.json").write_text(json.dumps({{"tree":{tree(7)!r},"label":"first"}}))
p.write_text({value!r})
git("add","code_under_test.py")
p.write_text({tree(0, 2)["code_under_test.py"]!r})
"""
            out = self.job(run, commands, limit=1)
            self.assertEqual(out["git_history"]["index"], status)
            self.assertEqual(out["terminal"], digest(tree(0, 2)))
        self.assertEqual(len(self.log.snapshots()), 4)

    def test_respect_combined_limit_and_keep_terminal(self):
        result = self.job("two", change((1,)) + change((0, 2)) + END, limit=1)
        self.assertEqual(result["git_history"]["captured"], 1)
        self.assertEqual(result["git_history"]["skipped"], 1)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(
            [r["tree"] for r in self.log.snapshots()], [digest(tree(1)), digest(tree())]
        )

    def test_invalid_commit_does_not_hide_good_commit_or_final_tree(self):
        invalid = """
p.write_bytes(b"bad\\x00content")
git("commit","-qam","temporary binary")
"""
        outcome = self.job("mixed", invalid + change((1,)) + END)
        self.assertEqual(outcome["git_history"]["skipped"], 1)
        self.assertEqual(outcome["git_history"]["captured"], 1)
        self.assertEqual(outcome["terminal"], digest(tree()))
        self.assertEqual(self.log.snapshots()[0]["tree"], digest(tree(1)))

    def test_replaced_git_metadata_does_not_cancel_terminal(self):
        outcome = self.job(
            "gone",
            'Path(".git").rename(".other")\n' + f"p.write_text({tree(1)['code_under_test.py']!r})",
        )
        self.assertEqual(outcome["status"], "exit")
        self.assertTrue(outcome["git_history"]["unavailable"])
        self.assertEqual([r["tree"] for r in self.log.snapshots()], [digest(tree(1))])

    def test_unrelated_new_root_is_skipped(self):
        commands = 'git("switch","--orphan","other")\n' + change((1, 2)) + END
        outcome = self.job("other", commands)
        self.assertEqual(outcome["git_history"]["captured"], 0)
        self.assertEqual(outcome["git_history"]["skipped"], 1)
        self.assertEqual(outcome["terminal"], digest(tree()))
        self.assertEqual(len(self.log.snapshots()), 1)

    def test_valid_commit_is_retained_if_terminal_bytes_are_invalid(self):
        with self.assertRaises(ValueError):
            self.job("bad-terminal", change((1, 2)) + 'p.write_bytes(b"bad\\x00content")')
        outcome = self.log.runs()[0]["outcome"]
        self.assertEqual(outcome["status"], "interrupted")
        self.assertEqual(outcome["git_history"]["captured"], 1)
        self.assertNotIn("terminal", outcome)
        self.assertEqual([r["tree"] for r in self.log.snapshots()], [digest(tree(1, 2))])
