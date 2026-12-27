import io
import json
import sys

from test_engine import Project, tree

from mosaic.adapters import _mini, codex_usage, import_trace
from mosaic.engine import recover
from mosaic.execution import capture
from mosaic.workspace import digest


class AdapterTests(Project):
    def test_codex_stream_and_private_events(self):
        completed = {"type": "turn.completed", "usage": {"input_tokens": 43, "output_tokens": 7}}
        stream = io.BytesIO(
            b'not json\n{"type":"note","message":"private"}\n'
            + (json.dumps(completed) + "\n").encode() * 2
        )
        self.assertEqual(
            codex_usage(stream),
            {"completed_turns": 2, "reported": {"input_tokens": 86, "output_tokens": 14}},
        )
        result = capture(
            self.log,
            "tiny",
            [sys.executable, "-c", f"print('private info');print({json.dumps(completed)!r})"],
            meter="codex",
        )
        self.assertEqual(result["usage"]["reported"]["input_tokens"], 43)
        self.assertNotIn("private info", str(self.log.runs()))

    def test_trajectory_only_uses_matching_git_diff_tool_calls(self):
        messages = []
        for i, cmd in enumerate(
            [
                "git log -p",
                "git diff | tail",
                "git diff -- code_under_test.py",
                "git diff HEAD",
                "git diff && echo hijack",
                "git diff",
            ]
        ):
            messages.extend(
                [
                    {
                        "role": "assistant",
                        "extra": {
                            "actions": [{"command": cmd, "tool_call_id": str(i)}],
                            "timestamp": i + 1,
                            "response": {"usage": {"prompt_tokens": 12, "completion_tokens": 3}},
                        },
                    },
                    {
                        "role": "tool",
                        "tool_call_id": str(i),
                        "extra": {
                            "raw_output": self.ws.patch(tree(i + 1)).decode(),
                            "returncode": 0 if i != 5 else 1,
                        },
                    },
                ]
            )
        trace = {
            "info": {
                "submission": self.ws.patch(tree(1)).decode(),
                "model_stats": {"api_calls": 6, "instance_cost": 0},
            },
            "messages": messages,
        }
        path = self.root / "sample.json"
        path.write_text(json.dumps(trace))
        summary = import_trace(self.log, "mini", path)
        self.assertEqual(summary["accepted"], 3)
        self.assertEqual(summary["observed_span"], 5)
        self.assertEqual(summary["reported"]["prompt_tokens"], 72)
        self.assertEqual(
            [s["tree"] for s in self.log.snapshots()], [digest(tree(x)) for x in [3, 4, 1]]
        )
        self.assertIsNone(self.log.runs()[0]["usd"])
        with self.assertRaises(ValueError):
            import_trace(self.log, "mini", path)

    def test_only_repeated_startup_warning_on_in_scope_diff(self):
        header = "/home/user/.bashrc: line 2: /opt/absent: No such file or directory\n"
        delta = self.ws.patch(tree(1)).decode()
        rows = []
        for i, (cmd, output) in enumerate(
            [
                ("git diff", header + delta),
                ("git diff", header + "commit log\n" + delta),
                ("git diff", "another banner\n" + delta),
                ("git diff", "another banner\n" + delta),
                ("git diff other.py", header + delta),
                ("pwd", header + "/test\n"),
            ]
        ):
            key = str(i)
            rows.extend(
                [
                    {
                        "role": "assistant",
                        "extra": {"actions": [{"tool_call_id": key, "command": cmd}]},
                    },
                    {
                        "role": "tool",
                        "tool_call_id": key,
                        "extra": {"raw_output": output, "returncode": 0},
                    },
                ]
            )
        data = {"info": {"submission": header + delta}, "messages": rows}
        edits, info = _mini(data, self.ws.base)
        self.assertEqual(edits, [("diff-1", delta), ("terminal", delta)])
        self.assertEqual(info["shell_diagnostic_removed"], ["diff-1", "terminal"])
        one, _ = _mini({"info": {}, "messages": rows[:2]}, self.ws.base)
        self.assertEqual(one, [])

    def test_prediction_and_duplicate(self):
        row = {"instance_id": "abc", "model_patch": self.ws.patch(tree(1)).decode()}
        p = self.root / "preds.jsonl"
        p.write_text((json.dumps(row) + "\n") * 2)
        with self.assertRaises(ValueError):
            import_trace(self.log, "a", p, instance="abc")
        self.assertFalse(self.log.snapshots())
        p.write_text(json.dumps(row))
        import_trace(self.log, "a", p, instance="abc")
        self.assertEqual(self.log.snapshots()[0]["tree"], digest(tree(1)))

    def test_array_predictions_and_unknown_latency(self):
        row = {"instance_id": "abc", "model_patch": self.ws.patch(tree(1, 2)).decode()}
        archive = self.root / "all_preds.jsonl"
        for invalid, error in (
            ([row, row], ValueError),
            ([None, row], TypeError),
            ([{}], TypeError),
        ):
            archive.write_text(json.dumps(invalid, indent=2))
            with self.assertRaises(error):
                import_trace(self.log, "archive", archive, instance="abc")
        self.assertFalse(self.log.runs())
        archive.write_text(json.dumps([{"instance_id": "other"}, row], indent=2))
        import_trace(self.log, "archive", archive, instance="abc", usd=0.1)
        run = capture(self.log, "known", [sys.executable, "-c", "pass"], usd=0.2)
        result, _ = recover(self.log, budget=0)
        self.assertEqual(result["status"], "selected")
        cost = result["cost"]
        self.assertAlmostEqual(cost["total_agent_usd"], 0.3)
        self.assertEqual(cost["recorded_agent_seconds"], run["elapsed"])
        self.assertEqual(cost["untimed_runs"], ["archive"])
        self.assertIsNone(cost["agent_elapsed_seconds"])
        self.assertIsNone(cost["observed_trace_span_seconds"])

    def test_reuse_adds_a_fresh_candidate_per_call(self):
        self.log.record("a", "first", tree(6, 9, 8))
        first, _ = recover(self.log, budget=1, reuse=True)
        second, _ = recover(self.log, budget=1, reuse=True)
        self.assertEqual(first["attempts"], 1)
        self.assertEqual(second["attempts"], 1)
        self.assertEqual(len(second["trace"]), len(first["trace"]) + 1)
        self.assertTrue(any(row["cached"] for row in second["trace"] if row["role"] == "search"))

    def test_fast_revert_uses_a_local_hook_without_ledger_access(self):
        from pathlib import Path

        library = Path(__file__).resolve().parents[1]
        script = f"""import os,sys,subprocess
from pathlib import Path
os.environ.pop('MOSAIC_STATE',None)
os.environ['PYTHONPATH']={str(library)!r}
p=Path('code_under_test.py')
initial=p.read_bytes()
p.write_text({tree(1, 2)["code_under_test.py"]!r})
subprocess.run([sys.executable,'-m','mosaic','checkpoint','before-revert'],check=True)
p.write_bytes(initial)
raise SystemExit(17)
"""
        out = capture(self.log, "short", [sys.executable, "-c", script], interval=300, timeout=120)
        self.assertEqual(out["exit"], 17)
        self.assertEqual(out["events"], 1)
        self.assertEqual(out["samples"], 0)
        self.assertEqual(out["terminal"], digest(tree()))
        self.assertEqual(self.log.snapshots()[0]["label"], "event-before-revert")
        report, _ = recover(self.log, budget=0)
        self.assertEqual(report["status"], "selected")
        self.assertFalse(report["new_over_failed_pool"])
