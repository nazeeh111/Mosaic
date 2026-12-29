"""Exercise the worker protocol without a client installation or provider."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_engine import Project, tree

from mosaic.control import resume_point
from mosaic.engine import recover
from mosaic.execution import capture as run_worker
from mosaic.worker_mcp import LIMIT, META, MODERN, Worker
from mosaic.workspace import digest

VIEW = {
    "goal": "Keep the first edit",
    "paths": ["code.py", "lib.py"],
    "checks": ["ok", "still_missing"],
    "requires": {"code.py": ["lib.py"]},
    "resume": {"scope": "observed", "preserve": ["ok"], "missing": ["still_missing"]},
}
TASK = {
    **VIEW,
    "support": ["private"],
    "resume": {**VIEW["resume"], "reproduce": ["private"], "examples": {"private": "diff"}},
}
META_INFO = {META + "protocolVersion": MODERN, META + "clientCapabilities": {}}


def message(method, seq=1, **params):
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if seq is not None:
        msg["id"] = seq
    return msg


def capture(label, seq=1, **args):
    return message(
        "tools/call",
        seq,
        name="mosaic_checkpoint",
        arguments={"label": label, **args},
        _meta=META_INFO,
    )


def read(reply):
    return json.loads(reply["result"]["content"][0]["text"])


class Protocol(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.events = self.root / ".mosaic/events"
        self.events.mkdir(parents=True)
        (self.root / "code.py").write_bytes(b"early\r\n")
        self.env = {
            "MOSAIC_TASK": json.dumps(TASK),
            "MOSAIC_ROOT": str(self.root),
            "MOSAIC_STATE": str(self.root / "private"),
        }

    def stream(self, *items, env=True, expected=0):
        data = b"".join(
            (item if isinstance(item, bytes) else json.dumps(item).encode()) + b"\n"
            for item in items
        )
        done = subprocess.run(
            [sys.executable, "-B", "-m", "mosaic", "worker-mcp"],
            input=data,
            check=False,
            env={"PATH": os.environ["PATH"], **(self.env if env else {})},
            capture_output=True,
            cwd=Path(__file__).resolve().parents[1],
            timeout=30,
        )
        self.assertEqual(done.returncode, expected, done.stderr)
        self.assertNotIn(b"private", done.stdout)
        self.assertNotIn(b"early", done.stdout)
        self.assertFalse((self.root / "private").exists())
        return [json.loads(line) for line in done.stdout.splitlines()]

    def test_request_metadata_and_queued_tree(self):
        discovery, tools, task, receipt = self.stream(
            message("server/discover", _meta=META_INFO),
            message("tools/list", 2, _meta=META_INFO),
            message("tools/call", 3, name="mosaic_task", _meta=META_INFO),
            capture("before undo", 4),
        )
        self.assertIn(MODERN, discovery["result"]["supportedVersions"])
        for response in (discovery, tools):
            self.assertEqual(response["result"]["ttlMs"], 0)
            self.assertEqual(response["result"]["cacheScope"], "public")
        self.assertEqual(
            [t["name"] for t in tools["result"]["tools"]], ["mosaic_task", "mosaic_checkpoint"]
        )
        self.assertEqual(read(task), VIEW)
        self.assertNotIn("cacheScope", task["result"])
        self.assertEqual(receipt["result"]["resultType"], "complete")
        (self.root / "code.py").write_bytes(b"later")
        tree = {"code.py": "early\r\n", "lib.py": None}
        self.assertEqual(
            read(receipt), {"label": "before undo", "tree": digest(tree), "queued": True}
        )
        (event,) = self.events.iterdir()
        self.assertEqual(event.suffix, ".json")
        self.assertEqual(json.loads(event.read_bytes()), {"label": "before undo", "tree": tree})

    def test_legacy_and_notifications(self):
        no, init, listing, task = self.stream(
            message("tools/call", name="mosaic_checkpoint", arguments={"label": "too soon"}),
            message(
                "initialize",
                2,
                protocolVersion="2025-06-18",
                capabilities={},
                clientInfo={"name": "a", "version": "0"},
            ),
            message("notifications/initialized", None),
            message("tools/list", "tools"),
            message("tools/call", None, name="mosaic_checkpoint", arguments={"label": "silent"}),
            message("tools/call", 4, name="mosaic_task", arguments={}),
        )
        self.assertEqual(no["error"]["code"], -32602)
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(listing["id"], "tools")
        self.assertNotIn("resultType", listing["result"])
        self.assertEqual(read(task), VIEW)
        self.assertFalse(list(self.events.iterdir()))

    def test_unknown_inputs_and_malformed_lines_leave_no_events(self):
        malformed = json.dumps(capture("before")).replace(
            '"label":', '"label": "duplicate", "label":'
        )
        rows = self.stream(
            b"\xff",
            b"{",
            malformed.encode(),
            json.dumps(capture(float("nan"))).encode(),
            capture("a", True),
            message("tools/list", _meta={META + "protocolVersion": MODERN}),
            message("server/discover", _meta={**META_INFO, META + "protocolVersion": "unknown"}),
            message("tools/call", _meta=META_INFO, name="shell"),
            message("unknown", _meta=META_INFO),
            capture("a", None),
            capture("a", path="other.py"),
            capture(""),
            capture("bad\nlabel"),
            capture(None),
            capture("z" * 201),
            message("ping", 9),
        )
        self.assertEqual(
            [r["error"]["code"] for r in rows[:9]],
            [-32700] * 4 + [-32600, -32602, -32022, -32602, -32601],
        )
        self.assertEqual([r["result"]["isError"] for r in rows[9:-1]], [True] * 5)
        self.assertEqual(rows[-1]["result"], {})
        self.assertFalse(list(self.events.iterdir()))

    def test_fail_closed_at_worker_boundaries(self):
        self.assertFalse(self.stream(capture("a"), env=False, expected=2))
        self.assertFalse(self.stream(b" " * LIMIT, capture("a"), expected=2))
        with patch.dict(os.environ, self.env):
            w = Worker()
            outside = self.root / "other"
            outside.write_text("private")
            (self.root / "lib.py").symlink_to(outside)
            self.assertTrue(w.request(capture("a"))["result"]["isError"])
            (self.root / "lib.py").unlink()
            self.assertEqual(w.count, 0)
            w.count = 128
            self.assertTrue(w.request(capture("b"))["result"]["isError"])
            w.count = 0
            old = self.events.rename(self.root / "old")
            self.events.mkdir()
            self.assertTrue(w.request(capture("c"))["result"]["isError"])
            self.assertFalse(list(old.iterdir()) + list(self.events.iterdir()))


class Handoff(Project):
    def test_resumed_worker_reads_exact_gap_and_loses_its_edit(self):
        self.log.record("first", "terminal", tree(1))
        report, folder = recover(self.log, budget=2)
        self.assertEqual(report["status"], "exhausted")
        start, task = resume_point(self.log, folder / "next.json")
        self.assertEqual(start, tree(1))
        script = """
import json, os, subprocess, sys
from pathlib import Path
before = Path('code_under_test.py').read_text()
Path('code_under_test.py').write_text(sys.argv[1])
env = {k: os.environ[k] for k in ('PATH', 'MOSAIC_TASK', 'MOSAIC_ROOT')}
cmd = [sys.executable, '-I', '-B', '-c', sys.argv[2], 'worker-mcp']
out = subprocess.check_output(cmd, input=sys.argv[3], text=True, env=env)
Path('code_under_test.py').write_text(before)
task, edit = [json.loads(json.loads(s)['result']['content'][0]['text']) for s in out.splitlines()]
assert task['resume']['missing'] == ['y'] and set(task['resume']['preserve']) == {'x','z'}
assert 'reproduce' not in task['resume'] and edit['queued']
sys.exit(17)
"""
        bootstrap = (
            f"import sys;sys.path.insert(0,{str(Path(__file__).resolve().parents[1])!r});"
            "from mosaic.cli import main;sys.exit(main())"
        )
        lines = [message("tools/call", _meta=META_INFO, name="mosaic_task"), capture("try", 2)]
        result = run_worker(
            self.log,
            "second",
            [
                sys.executable,
                "-c",
                script,
                tree(1, 2)["code_under_test.py"],
                bootstrap,
                "".join(json.dumps(m) + "\n" for m in lines),
            ],
            tree=start,
            task=task,
            interval=120,
            timeout=90,
            usd=0,
        )
        self.assertEqual((result["exit"], result["events"], result["samples"]), (17, 1, 0))
        self.assertFalse(result["independent"])
        self.assertEqual(result["terminal"], digest(start))
        saved = self.log.snapshots()[-2]
        self.assertEqual((saved["label"], saved["tree"]), ("event-try", digest(tree(1, 2))))
        recovered, _ = recover(self.log, budget=0)
        self.assertEqual(recovered["tree"], saved["tree"])
        self.assertFalse(recovered["new_over_failed_pool"])
