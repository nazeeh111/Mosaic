"""A printed range can propose bytes, never certify a complete worker program."""

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from test_fragments import pair

from mosaic.adapters import _mini, import_trace
from mosaic.audit import audit
from mosaic.cli import main
from mosaic.control import certify
from mosaic.engine import recover
from mosaic.excerpts import project, selection
from mosaic.fragments import projected
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

SOURCE = "preamble\nA\nB\nold\nold2\nC\nD\nend\n"
DISPLAY = "A\nB\nnew\nC\nD\n"
EDIT = "sed -n '2,6p' file.txt"
EXPECTED = SOURCE.replace("old\nold2\n", "new\n")
OPTIONS = {"file.txt": SOURCE}
SPEC = {
    "version": 1,
    "paths": list(OPTIONS),
    "goal": "preserve the context and replace the interior",
    "checks": {
        "correct": [
            "{python}",
            "-c",
            f"import pathlib; raise SystemExit(pathlib.Path('file.txt').read_text()!={EXPECTED!r})",
        ]
    },
}


class Anchors(unittest.TestCase):
    def test_recognize_only_the_requested_literal_range(self):
        for cmd in (EDIT, "sed -n 2,6p ./file.txt", 'sed -n "2,6p" -- file.txt'):
            self.assertEqual(selection(cmd, OPTIONS), ("file.txt", 2, 6))
        for cmd in (
            None,
            0,
            EDIT + "; true",
            EDIT + "\n",
            EDIT + " > x",
            EDIT + " file.txt",
            EDIT.replace("2,6", "1,500"),
            EDIT.replace("2,6", "0,7"),
            EDIT.replace("file.txt", "../file.txt"),
            "sed -n '2,$p' file.txt",
        ):
            self.assertIsNone(selection(cmd, OPTIONS))

    def test_missing_truncated_shifted_or_ambiguous_evidence(self):
        self.assertEqual(
            project(OPTIONS, {"file.txt": DISPLAY}, {"lines": [2, 6]}), {"file.txt": EXPECTED}
        )
        for original, shown in [
            (SOURCE, DISPLAY[:-1]),
            (SOURCE, DISPLAY.replace("new", "[output truncated]")),
            (SOURCE, DISPLAY + "...\n"),
            ("extra\n" + SOURCE, DISPLAY),
            (SOURCE + "C\nD\n", DISPLAY),
            (SOURCE + "A\nB\n", DISPLAY),
            (SOURCE, DISPLAY.replace("A", "X")),
            (SOURCE, DISPLAY.replace("new", "\x1b[0m")),
        ]:
            with self.assertRaises(ValueError):
                project({"file.txt": original}, {"file.txt": shown}, {"lines": [2, 6]})

    def test_only_strip_a_repeated_startup_warning_and_the_exact_number_of_lines(self):
        header = "/home/user/.profile: line 11: /missing: No such file or directory\n"
        for message, other, expected in [
            (header + DISPLAY, [], False),
            (header + DISPLAY, pair("pwd", header + "/home\n", "another", 1), False),
            (header + DISPLAY, pair("pwd", header + "/home\n", "another", False), False),
            (header + DISPLAY + "last\n", pair("pwd", header + "/home\n", "another"), False),
            (header + DISPLAY, pair("pwd", header + "/home\n", "another"), True),
        ]:
            excerpts = []
            _, info = _mini(
                {"info": {}, "messages": [*pair(EDIT, message), *other]}, OPTIONS, excerpts=excerpts
            )
            self.assertEqual(excerpts[0][2], DISPLAY if expected else message)
            self.assertEqual(
                info.get("shell_diagnostic_removed", []), ["lines-1"] if expected else []
            )

    def test_duplicate_or_failed_logs_are_ignored(self):
        good = pair(EDIT, DISPLAY)
        for messages in [
            pair(EDIT, DISPLAY, code=1),
            pair(EDIT, DISPLAY, code=False),
            good + good,
            [*good, good[1]],
            list(reversed(good)),
        ]:
            excerpts = []
            _mini({"info": {}, "messages": messages}, OPTIONS, excerpts=excerpts)
            self.assertEqual(excerpts, [])


class Extracted(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        git(self.repo, "init", "-q")
        (self.repo / "file.txt").write_text(SOURCE)
        git(self.repo, "add", "file.txt")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=user@localhost",
            "commit",
            "-qm",
            "start",
        )
        self.ledger = self.open("state")
        self.trace = self.repo / "trace.json"
        terminal = {"file.txt": SOURCE.replace("old2", "still wrong")}
        patch = self.ledger.ws.patch(terminal).decode()
        self.trace.write_text(
            json.dumps({"messages": pair(EDIT, DISPLAY), "info": {"submission": patch}})
        )

    def open(self, name):
        return self.enterContext(Ledger(self.repo / name, self.repo, SPEC))

    def test_end_to_end_with_one_editable_file(self):
        other = self.open("plain")
        self.assertEqual(import_trace(other, "worker", self.trace)["accepted"], 1)
        self.assertEqual(len(other.snapshots()), 1)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(
                main(
                    [
                        "--state",
                        str(self.ledger.state),
                        "ingest",
                        "w",
                        str(self.trace),
                        "--excerpts",
                    ]
                ),
                0,
            )
        self.assertEqual(json.loads(out.getvalue())["excerpts"], 1)
        part, complete = self.ledger.snapshots()
        self.assertEqual(self.ledger.observation(part), {"file.txt": DISPLAY})
        self.assertEqual(projected(self.ledger, part), {"file.txt": EXPECTED})
        with self.assertRaisesRegex(ValueError, "corrupted"):
            self.ledger.tree(part["tree"])
        no, _ = recover(self.ledger, budget=0)
        self.assertIsNone(no["winner"])
        result, folder = recover(self.ledger, budget=1, reuse=True, reduce=False)
        self.assertEqual(result["attempts"], 1)
        self.assertTrue(result["excerpt_match"])
        self.assertFalse(result["new_over_failed_pool"])
        self.assertEqual(result["tree"], digest({"file.txt": EXPECTED}))
        self.assertEqual(result["cost"]["distinct_excerpts"], 1)
        self.assertEqual(result["cost"]["fragment_queries"], 1)
        self.assertEqual(result["trace"][-1]["role"], "search")
        path = folder / "report.json"
        self.assertTrue(audit(self.ledger, path)["decision_replay"])
        gate = {
            **SPEC,
            "checks": {
                "other": [
                    "{python}",
                    "-c",
                    "import pathlib; raise SystemExit('new' not in pathlib.Path('file.txt').read_text())",
                ]
            },
        }
        proof = certify(self.ledger, path, gate)
        self.assertTrue(proof["passed"])
        self.assertTrue(proof["excerpt_match"])
        self.assertFalse(proof["new_over_failed_pool"])
        self.assertEqual([r["tree"] for r in proof["inputs"]], [complete["tree"]])
        self.assertEqual((self.repo / "file.txt").read_text(), SOURCE)
        self.ledger.record("later", "end", {"file.txt": EXPECTED})
        selected, _ = recover(self.ledger, budget=0, reuse=True)
        self.assertEqual(selected["status"], "selected")

    def test_raw_excerpt_survives_peers_and_cannot_be_relabelled(self):
        import_trace(self.ledger, "source", self.trace, excerpts=True)
        bundle = self.ledger.export()
        self.assertEqual(bundle["content"]["version"], 3)
        peer = self.open("peer")
        self.assertEqual(peer.ingest(bundle, "team"), 2)
        self.assertEqual(projected(peer, peer.snapshots()[0]), {"file.txt": EXPECTED})
        for field in ("kind", "lines", "raw", "format"):
            altered = copy.deepcopy(bundle["content"])
            row = altered["snapshots"][0]
            if field == "kind":
                del row["fragment"]
            elif field == "lines":
                row["fragment"]["lines"][1] += 1
            elif field == "raw":
                altered["trees"][row["tree"]]["file.txt"] += "extra"
            else:
                altered["version"] = 2
            clean = self.open("peer-" + field)
            with self.assertRaises(ValueError):
                clean.ingest({"content": altered, "digest": digest(altered)}, "prefix")
            self.assertEqual(clean.snapshots(), [])
        with peer.db:
            peer.db.execute("DELETE FROM meta WHERE key='fragment:1'")
        with self.assertRaisesRegex(ValueError, "corrupted"):
            recover(peer, budget=0)
