"""Exercise dry-run, review and verification boundaries through the public CLI."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from test_engine import Project

from bench.fallback_recover import attempt
from mosaic.engine import recover
from mosaic.workspace import digest, git

HEADER = "def field(row):\n"
SOURCE = HEADER + "    return 'old'\n"
TERM = 'row.get("id")'
A = HEADER + f"    return {TERM} or 'old'\n"
B = HEADER + f"    v = {TERM}\n    if v:\n        return v\n    return 'old'\n"
EXPECTED = HEADER + f"    return {TERM}\n"


class Recovery(Project):
    def project(self, expect, donors=(A, B)):
        file = self.repo / "field.py"
        file.write_text(SOURCE)
        git(self.repo, "add", "field.py")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "fallback",
        )
        spec = {
            "version": 1,
            "goal": "Respect the label",
            "paths": ["field.py"],
            "checks": {
                "choice": [
                    "{python}",
                    "-B",
                    "-c",
                    "from field import field; assert field({'id':'a'})=='a'",
                ],
                "absent": [
                    "{python}",
                    "-B",
                    "-c",
                    f"from field import field; assert field({{}})=={expect!r}",
                ],
            },
        }
        ledger = self.create(self.root / "case", spec)
        for n, text in enumerate(donors):
            ledger.record(f"editor-{n}", "abandoned", {"field.py": text})
        report, root = recover(ledger, budget=0)
        self.assertEqual(report["residual"]["missing"], ["absent"])
        self.card, self.log = root / "next.json", ledger
        self.export = self.root / "candidate.patch"
        file.write_text("private edits\n")
        return file

    def cli(self, flag, expected=0):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "bench.fallback_recover",
                "--state",
                str(self.log.state),
                str(self.card),
                flag,
                str(self.export),
            ],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        return result.stderr if expected == 2 else json.loads(result.stdout)

    def count(self):
        return self.log.db.execute("SELECT count(*) FROM evidence").fetchone()[0]

    def test_original_checkout_and_review_are_preserved(self):
        path = self.project(None)
        first = self.count()
        offer = self.cli("--out")
        self.assertEqual(offer["status"], "unverified")
        self.assertEqual(offer["tree"], digest({"field.py": EXPECTED}))
        if os.name == "posix":
            self.assertFalse(self.export.stat().st_mode & 0o077)
        content = self.export.read_bytes()
        self.cli("--out", expected=2)
        self.assertEqual(content, self.export.read_bytes())
        self.export.write_bytes(content + b" ")
        self.assertIn("differs", self.cli("--verify", expected=2))
        self.assertEqual(first, self.count())
        self.export.write_bytes(content)
        accepted = self.cli("--verify")
        self.assertEqual(accepted["status"], "public_pass")
        self.assertEqual(accepted["evidence"], [first + 2, first + 3])
        self.assertEqual(accepted["witness"], first + 1)
        self.assertEqual(self.count(), first + 3)
        self.assertIn("superseded", self.cli("--verify", expected=2))
        self.assertEqual(path.read_text(), "private edits\n")

    def test_failed_attempt_is_evidence_and_not_retried(self):
        self.project("none")
        first = self.count()
        with patch("mosaic.execution.execute", side_effect=AssertionError("ran a command")):
            attempt(self.log, self.card, out=self.export)
        failed = attempt(self.log, self.card, verify=self.export)
        self.assertEqual(failed["status"], "miss")
        self.assertEqual(self.count(), first + 2)
        another = self.root / "another.patch"
        self.assertEqual(attempt(self.log, self.card, out=another)["status"], "no_proposal")
        self.assertFalse(another.exists())

    def test_unreviewed_new_input_and_modified_card_block_export(self):
        self.project(None)
        old = self.card.read_bytes()
        self.card.write_text("{}")
        with self.assertRaises(ValueError):
            attempt(self.log, self.card, out=self.export)
        self.card.write_bytes(old)
        self.log.record("later", "partial", {"field.py": A})
        with self.assertRaisesRegex(ValueError, "changed inputs"):
            attempt(self.log, self.card, out=self.export)
        self.assertFalse(self.export.exists())
