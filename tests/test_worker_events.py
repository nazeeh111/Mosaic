"""Repeated writes with the same event identity consume a single snapshot."""

import json
import os
import sys
from unittest.mock import patch

from test_engine import Project, tree

from mosaic.execution import capture, checkpoint
from mosaic.workspace import digest

SEND = """import json, sys
from pathlib import Path
events = Path('.mosaic/events')
for i, event in enumerate(json.loads(sys.argv[1])):
    (events / f'{i:04}.json').write_text(json.dumps(event))
sys.exit(17)
"""


def event(label, *values):
    return {"label": label, "tree": tree(*values)}


class WorkerEvents(Project):
    def send(self, events, limit=128):
        result = capture(
            self.log,
            "run",
            [sys.executable, "-c", SEND, json.dumps(events)],
            interval=120,
            timeout=90,
            limit=limit,
        )
        self.assertEqual(result["exit"], 17)
        self.assertEqual(result["samples"], 0)
        self.assertEqual(result["terminal"], digest(tree()))
        self.assertEqual(self.log.runs()[0]["outcome"], result)
        return result

    def test_client_retries_leave_room_for_a_later_edit(self):
        out = self.send([event("one", 1)] * 128 + [event("two", 1, 2)])
        self.assertEqual((out["events"], out["duplicate_events"]), (2, 127))
        self.assertEqual((out["event_overflow"], out["skipped"]), (0, 0))
        self.assertEqual(
            [(r["label"], r["tree"]) for r in self.log.snapshots()],
            [
                ("event-one", digest(tree(1))),
                ("event-two", digest(tree(1, 2))),
                ("terminal", digest(tree())),
            ],
        )

    def test_identity_includes_label_and_tree_across_polls(self):
        def sequence(root, argv, timeout, *, observe, env, **kw):
            with patch.dict(os.environ, env):
                for label, value in [("try", 1), ("other", 1), ("try", 2), ("try", 1)]:
                    for path, text in tree(value).items():
                        (root / path).write_text(text)
                    checkpoint(label)
                    observe()
            return {"exit": 1, "status": "exit", "stdout": "", "stderr": ""}

        with patch("mosaic.execution.execute", sequence):
            out = capture(self.log, "poll", ["scripted-worker"], limit=3)
        self.assertEqual((out["events"], out["duplicate_events"]), (3, 1))
        self.assertEqual((out["samples"], out["skipped"]), (0, 0))
        self.assertEqual(out["terminal"], digest(tree(1)))

    def test_hold_blank_only_writes_for_one_poll_but_retain_persistent_and_explicit_ones(self):
        blank = {"code_under_test.py": ""}

        def sequence(root, argv, timeout, *, observe, env, **kw):
            with patch.dict(os.environ, env):
                path = root / "code_under_test.py"
                path.write_bytes(b"")
                observe()
                path.write_text(tree(1)["code_under_test.py"])
                observe()
                path.write_bytes(b"")
                observe()
                observe()
                checkpoint("intentional")
            return {"exit": 1, "status": "exit", "stdout": "", "stderr": ""}

        with patch("mosaic.execution.execute", sequence):
            outcome = capture(self.log, "blank", ["scripted-worker"])
        self.assertEqual((outcome["deferred_empty_polls"], outcome["samples"]), (2, 2))
        self.assertEqual(
            [(r["label"], r["tree"]) for r in self.log.snapshots()],
            [
                ("sample-1", digest(tree(1))),
                ("sample-2", digest(blank)),
                ("event-intentional", digest(blank)),
                ("terminal", digest(blank)),
            ],
        )

    def test_unique_snapshot_and_decode_limits_are_separate(self):
        out = self.send(
            [event("one", 1), event("two", 2), event("third", 3), event("one", 1), event("one", 1)],
            limit=1,
        )
        self.assertEqual((out["events"], out["duplicate_events"]), (1, 1))
        self.assertEqual((out["event_overflow"], out["skipped"]), (1, 3))
        self.assertEqual([r["label"] for r in self.log.snapshots()], ["event-one", "terminal"])

    def test_invalid_files_count_toward_the_decode_limit(self):
        # No event passed validation in the first four files. Do not start
        # parsing additional files just because a snapshot slot is free.
        out = self.send([{}] * 4 + [event("too late", 1)], limit=1)
        self.assertEqual((out["events"], out["duplicate_events"]), (0, 0))
        self.assertEqual((out["event_overflow"], out["skipped"]), (1, 5))
        self.assertEqual([r["label"] for r in self.log.snapshots()], ["terminal"])
