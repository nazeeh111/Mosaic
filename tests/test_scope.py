import sys

from test_engine import SPEC, Project, tree

from mosaic.audit import audit
from mosaic.control import certify
from mosaic.engine import recover
from mosaic.execution import capture, discover
from mosaic.ledger import Ledger
from mosaic.workspace import Workspace, git, validate_spec


class ScopeTests(Project):
    def pin(self):
        git(self.repo, "add", "--all")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "fixture",
        )

    def test_support_is_bound_to_source_and_confirmation(self):
        docs = self.repo / "docs"
        docs.mkdir()
        (docs / "shortcut").symlink_to("missing.txt")
        for name in ("support", "support-more"):
            folder = self.repo / name / "nested"
            folder.mkdir(parents=True)
            (folder / "sample").write_text("expected")
        (self.repo / "gate.py").write_text(
            "from code_under_test import f\nfrom pathlib import Path\n"
            "assert Path('support/nested/sample').read_text()=='expected'\n"
            "assert not Path('support-more').exists()\n"
            "assert f()==(1, 2, 0)\n"
        )
        self.pin()
        with self.assertRaisesRegex(ValueError, "unsupported Git entry"):
            self.create(self.root / "full", SPEC)
        spec = {**SPEC, "support": ["check.py", "support"]}
        ledger = self.create(self.root / "scoped", spec)
        self.assertEqual(
            set(ledger.ws.files), {"check.py", "support/nested/sample", "code_under_test.py"}
        )
        (self.repo / "support/nested/sample").write_text("dirty")
        with ledger.ws.checkout() as copy:
            self.assertEqual((copy / "support/nested/sample").read_text(), "expected")
            self.assertFalse((copy / "docs").exists())
            self.assertFalse((copy / "support-more").exists())
        cmd = [
            sys.executable,
            "-c",
            "import os,json,pathlib; assert json.loads(os.environ['MOSAIC_TASK'])['support']==['check.py','support']; assert not pathlib.Path('docs').exists()",
        ]
        self.assertEqual(capture(ledger, "support-test", cmd, timeout=30)["exit"], 0)
        ledger.record("left", "partial", tree(1))
        ledger.record("right", "partial", tree(0, 2))
        result, out = recover(ledger, budget=4)
        self.assertTrue(result["new_over_failed_pool"])
        report = out / "report.json"
        gate = {k: v for k, v in spec.items() if k != "probe"}
        gate.update(support=["gate.py", "support"], checks={"gate": ["{python}", "gate.py"]})
        self.assertTrue(certify(ledger, report, gate)["passed"])
        with Ledger(ledger.state) as reopened:
            self.assertTrue(audit(reopened, report)["consistent"])
            self.assertEqual(reopened.ws.spec["support"], spec["support"])
        with self.assertRaisesRegex(ValueError, "unsupported Git entry"):
            self.create(self.root / "link", {**spec, "support": ["docs"]})

    def test_refuse_missing_unsafe_or_aliased_support(self):
        for invalid in [
            None,
            True,
            "tests",
            ["../relative"],
            [""],
            [".mosaic"],
            ["tests", "Tests"],
            ["*.py"],
            ["/tmp"],
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_spec({**SPEC, "support": invalid})
        with self.assertRaisesRegex(ValueError, "no tracked input"):
            self.create(self.root / "missing", {**SPEC, "support": ["not-there"]})
        with self.assertRaisesRegex(ValueError, "conflicts with tracked"):
            self.create(
                self.root / "overlap", {**SPEC, "support": [], "paths": ["check.py/nested"]}
            )
        ws = Workspace(self.repo, self.root / "empty", "HEAD", {**SPEC, "support": []})
        self.assertEqual(set(ws.files), set(SPEC["paths"]))
        self.assertNotEqual(ws.key, self.ws.key)

    def test_scoped_discovery_and_patch_scope(self):
        (self.repo / "tests").mkdir()
        (self.repo / "tests/test_one.py").write_text(
            "import unittest\nfrom code_under_test import f\nclass T(unittest.TestCase):\n    def test_one(self): self.assertEqual(f()[0],1)\n"
        )
        self.pin()
        task = discover(
            self.repo, "HEAD", SPEC["paths"], "test", "tests", "test*.py", 30, support=["tests"]
        )
        self.assertEqual(task["support"], ["tests"])
        self.assertEqual(len(task["probe"]["names"]), 1)
        log = self.create(self.root / "discovered", task)
        with self.assertRaisesRegex(ValueError, "out-of-scope"):
            log.ws.apply(
                b"diff --git a/other b/other\nnew file mode 100644\n--- /dev/null\n+++ b/other\n@@ -0,0 +1 @@\n+bad\n"
            )

    def test_patch_decode_keeps_executables_and_preserves_the_full_test_copy(self):
        program = self.repo / "runner"
        program.write_text("hello\n")
        program.chmod(0o755)
        self.pin()
        ws = Workspace(
            self.repo,
            self.root / "mode",
            "HEAD",
            {**SPEC, "paths": ["runner"], "support": ["check.py"]},
        )
        changed = {"runner": "world\n"}
        self.assertEqual(ws.apply(ws.patch(changed)), changed)
        with ws.checkout(changed) as root:
            self.assertTrue((root / "check.py").is_file())
            self.assertTrue((root / "runner").stat().st_mode & 0o111)
        for raw in [
            b"diff --git a/runner b/runner\nold mode 100755\nnew mode 100644\n",
            b"diff --git a/check.py b/check.py\ndeleted file mode 100644\n--- a/check.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-import json\n",
            b"diff --git a/runner b/link\nsimilarity index 100%\nrename from runner\nrename to link\n",
            b"diff --git a/link b/link\nnew file mode 120000\n--- /dev/null\n+++ b/link\n@@ -0,0 +1 @@\n+runner\n",
        ]:
            with self.subTest(patch=raw), self.assertRaises(ValueError):
                ws.apply(raw)
