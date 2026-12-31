"""Exercise the live supervisor with actual failing processes and immutable evidence."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

from test_engine import Project, tree

from mosaic.audit import audit
from mosaic.control import drive
from mosaic.engine import recover
from mosaic.execution import capture
from mosaic.feedback import Lab, experiment, parse_predictions
from mosaic.worker_mcp import LIMIT, _probe_content
from mosaic.workspace import digest

SOURCE = Path(__file__).resolve().parents[1]


class Feedback(Project):
    def client(self, filename, body):
        return [
            sys.executable,
            "-B",
            "-c",
            f"""import json,sys,os,subprocess
from pathlib import Path
sys.path.insert(0,{str(SOURCE)!r})
from mosaic.feedback import probe
from mosaic.worker_mcp import Worker,MODERN,META
data=Path({str(filename)!r})
file=Path("code_under_test.py")
start=file.read_bytes()
{body}
file.write_bytes(start)
raise SystemExit(1)
""",
        ]

    def test_earlier_measurements_and_discarded_current_edits_make_a_fresh_patch(self):
        log = self.log
        path = self.root / "seen.json"
        first = tree(1, 0, 9)
        other = tree(0, 2, 9)
        self.assertNotEqual(first, other)
        args = self.client(
            path,
            f"""file.write_text({first["code_under_test.py"]!r})
question=probe("first",{{"x":True,"z":True}})
data.write_text(json.dumps(question))
""",
        )
        before = capture(log, "earlier", args, feedback=1, timeout=180, interval=240)
        self.assertEqual(before["exit"], 1)
        self.assertEqual(before["terminal"], digest(tree()))
        self.assertFalse(before["independent"])
        reply = json.loads(path.read_text())
        self.assertEqual(reply["prediction"]["contradicted"], ["z"])
        self.assertEqual(reply["current"]["gained"], ["x"])
        self.assertEqual(reply["current"]["lost"], ["z"])
        self.assertEqual(reply["best"]["tree"], digest(tree(1)))
        self.assertEqual(reply["best"]["missing"], ["y"])
        self.assertEqual(reply["conflict"]["incompatible"], ["y"])
        self.assertEqual(reply["patch"]["relative_to"], digest(first))
        self.assertTrue(reply["contrasts"])
        self.assertEqual(before["samples"], 0)
        self.assertEqual(before["events"], 1)
        self.assertTrue(
            audit(log, self.state / "results" / reply["report"] / "report.json")["decision_replay"]
        )
        path.unlink()
        args = self.client(
            path,
            f"""file.write_text({other["code_under_test.py"]!r})
m=Worker()
def rpc(method,**kw):
    return m.request({{"jsonrpc":"2.0","id":5,"method":method,"params":{{"_meta":{{META+"protocolVersion":MODERN,META+"clientCapabilities":{{}}}},**kw}}}})["result"]
tools=[t["name"] for t in rpc("tools/list")["tools"]]
new=rpc("tools/call",name="mosaic_probe",arguments={{"label":"second","expect":{{"y":True}}}})
answer=json.loads(new["content"][0]["text"])
data.write_text(json.dumps([tools,answer]))
if "patch" in answer:
    assert file.read_text()=={other["code_under_test.py"]!r}
    patch=Path(answer["patch"]["path"])
    subprocess.run(["git","apply","--check",str(patch)],check=True)
    subprocess.run(["git","apply",str(patch)],check=True)
    data.write_text(json.dumps([tools,answer,file.read_text()]))
""",
        )
        after = capture(log, "later", args, feedback=2, timeout=180, interval=240)
        observed = json.loads(path.read_text())
        self.assertEqual(len(observed), 3, observed)
        tools, answer, content = observed
        self.assertIn("mosaic_probe", tools)
        self.assertEqual(answer["prediction"]["contradicted"], [])
        self.assertEqual(answer["status"], "recovered")
        self.assertEqual(answer["best"]["tree"], digest(tree(1, 2)))
        self.assertEqual(answer["best"]["confirmed"], 2)
        self.assertEqual(content, tree(1, 2)["code_under_test.py"])
        self.assertEqual(after["terminal"], digest(tree()))
        self.assertEqual(
            [x["tree"] for x in log.snapshots()], list(map(digest, (first, tree(), other, tree())))
        )
        self.assertTrue(
            audit(log, self.state / "results" / answer["report"] / "report.json")["consistent"]
        )
        updated, folder = recover(log, reuse=True, budget=0)
        self.assertEqual(updated["tree"], digest(tree(1, 2)))
        self.assertTrue(updated["new_over_failed_pool"] and updated["cross_run_required"])
        self.assertEqual(updated["cost"]["recovery_model_calls"], 0)
        self.assertEqual(
            updated["cost"]["worker_test_processes"],
            sum(a["feedback"]["test_processes"] for a in (before, after)),
        )
        self.assertTrue(audit(log, folder / "report.json")["consistent"])

    def test_retry_charges_once_and_budget_holds(self):
        path = self.root / "limited.json"
        client = self.client(
            path,
            f"""file.write_text({tree(1)["code_under_test.py"]!r})
one=probe("attempt")
two=probe("attempt")
file.write_text({tree(0, 2)["code_under_test.py"]!r})
three=probe("one more")
data.write_text(json.dumps([one,two,three]))
""",
        )
        out = capture(self.log, "retries", client, feedback=1, timeout=180)
        one, two, three = json.loads(path.read_text())
        self.assertEqual(one["report"], two["report"])
        self.assertFalse(one["reused"])
        self.assertTrue(two["reused"])
        self.assertEqual(three["status"], "feedback_limit")
        self.assertEqual(out["feedback"]["test_processes"], one["test_processes"])
        self.assertTrue(
            audit(self.log, self.state / "results" / one["report"] / "report.json")["consistent"]
        )

    def test_skips_unmeasured_history_and_withholds_credit(self):
        self.log.record("untested", "working", tree(1, 2))
        key = self.log.record("now", "question", tree(1))
        report, dir_ = recover(self.log, method="intervene", reuse=True, budget=0, probe_tree=key)
        self.assertEqual(report["cost"]["unmeasured_history"], 1)
        self.assertEqual(report["live"]["inputs"], [key])
        self.assertEqual(report["residual"]["missing"], ["y"])
        self.assertTrue(audit(self.log, dir_ / "report.json")["consistent"])
        with self.assertRaisesRegex(ValueError, "recorded snapshot"):
            experiment(self.state, "0" * 64)

    def test_worker_cli_prediction_and_restarting_a_drive(self):
        path = self.root / "cli.json"
        client = self.client(
            path,
            f"""from mosaic.cli import main
from contextlib import redirect_stdout
file.write_text({tree(1, 2)["code_under_test.py"]!r})
with data.open("w") as out, redirect_stdout(out):
    rc = main(["probe","ready","--expect",json.dumps({{"x":False,"z":True}})])
    assert rc == 0
""",
        )
        plan = {
            "reserve_usd": 0,
            "search_budget": 0,
            "agents": [
                {
                    "name": "check",
                    "limit": 1,
                    "argv": client,
                    "feedback": 1,
                    "timeout": 180,
                    "reserve_usd": 0,
                    "interval": 240,
                }
            ],
        }
        first = drive(self.log, plan)
        reply = json.loads(path.read_text())
        self.assertEqual(reply["prediction"]["contradicted"], ["x"])
        self.assertEqual(first["calls"], {"check": 1})
        invoice = first["invocation"]
        self.assertEqual(invoice["feedback_attempts"], reply["attempts"])
        self.assertEqual(
            invoice["test_processes"],
            sum(
                len(json.loads(t[0])["commands"])
                for t in self.log.db.execute("SELECT record FROM evidence")
            ),
        )
        self.assertTrue(first["solved"])
        self.assertEqual(first["history"][0]["feedback"]["receipts"][0]["report"], reply["report"])
        folder = Path(first["history"][-1]["result"])
        cost = json.loads((folder / "report.json").read_text())["cost"]
        self.assertTrue(cost["worker_test_cost_complete"])
        self.assertEqual(cost["worker_test_processes"], reply["test_processes"])
        self.assertEqual(len(cost["worker_test_receipts"]), 1)
        self.assertTrue(drive(self.log, plan)["solved"])
        self.assertEqual(len(self.log.runs()), 1)
        self.assertTrue(audit(self.log, folder / "report.json")["decision_replay"])
        previous = self.log.runs()[0]
        previous["outcome"]["feedback"]["test_processes"] += 1
        self.log.finish_run(previous["run"], previous["outcome"])
        with self.assertRaisesRegex(ValueError, "worker test costs"):
            audit(self.log, folder / "report.json")

    def test_limits_and_failures_do_not_turn_into_evidence(self):
        events = self.root / "events"
        events.mkdir()
        tree_id = digest(tree(1))
        lab = Lab(self.log, events, 1)
        ids = ["a" * 32, "b" * 32, "c" * 32]
        with patch("mosaic.feedback.experiment", side_effect=ValueError("incomplete")) as run:
            lab.request({"id": ids[0], "expect": {"z": 1}}, tree_id)
            lab.request({"id": ids[1]}, tree_id)
            lab.request({"id": ids[1]}, tree_id)
            lab.request({"id": ids[2]}, digest(tree(2)), rejected=True)
            lab.jobs[tree_id].exception(timeout=10)
            lab.deliver()
            cost = lab.close()
        run.assert_called_once()
        replies = [json.loads((events / (token + ".reply")).read_text()) for token in ids]
        self.assertEqual(
            [r["status"] for r in replies], ["invalid_prediction", "inconclusive", "capture_limit"]
        )
        self.assertEqual(len(cost["receipts"]), 3)
        self.assertFalse(cost["cost_complete"])
        for value in ('{"x":true,"x":false}', "null", "[]"):
            with self.subTest(value=value), self.assertRaises((ValueError, TypeError)):
                parse_predictions(value)

    def test_pending_experiment_cannot_extend_worker_process_timeout(self):
        from concurrent.futures import Future

        # Keep the request pending without sleeping in the grader. Shutdown
        # can abandon work that has not yet begun.
        job = Future()
        path = self.root / "entered.json"
        client = self.client(
            path,
            f"""file.write_text({tree(1)["code_under_test.py"]!r})
from mosaic.execution import checkpoint
data.write_text("ready")
checkpoint("pending",request={{"id":"a"*32}})
import time
time.sleep(180)
""",
        )
        # Advance the worker deadline only once the request is pending.
        # Process startup itself can take several seconds on busy machines.
        with (
            patch("mosaic.feedback.ThreadPoolExecutor") as pool,
            patch("mosaic.execution.time", wraps=time) as clock,
        ):
            instance = pool.return_value
            instance.submit.return_value = job
            instance.shutdown.side_effect = lambda **_: job.cancel()
            clock.monotonic.side_effect = lambda: (
                time.monotonic() + (180 if instance.submit.called else 0)
            )
            result = capture(self.log, "slow", client, feedback=1, timeout=120, interval=240)
        self.assertEqual(result["status"], "timeout")
        self.assertTrue(path.is_file())
        self.assertEqual(result["feedback"]["receipts"][0]["status"], "cancelled")
        self.assertEqual(result["terminal"], digest(tree(1)))
        self.assertEqual(result["feedback"]["test_processes"], 0)
        self.assertTrue(result["feedback"]["cost_complete"])

    def test_large_tool_answer_is_counted_without_changing_the_receipt(self):
        names = [f"module.test_{i}" for i in range(10000)]
        reply = {
            "report": "receipt",
            "current": {"missing": names},
            "prediction": {"expected": {n: True for n in names}},
        }
        tool = _probe_content(reply)
        self.assertLess(len(json.dumps(tool)), LIMIT)
        sent = json.loads(tool["content"][0]["text"])
        self.assertTrue(sent["abridged"])
        self.assertEqual(sent["current"]["missing_count"], len(names))
        self.assertEqual(len(reply["current"]["missing"]), len(names))

    def test_bad_capacity_precedes_reservation(self):
        for bad in (True, -1, 0.2, 17):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "feedback"):
                capture(self.log, "bad", ["never"], feedback=bad)
            with self.subTest(plan=bad), self.assertRaisesRegex(ValueError, "feedback"):
                drive(
                    self.log,
                    {
                        "reserve_usd": 0,
                        "agents": [
                            {
                                "name": "x",
                                "argv": ["never"],
                                "limit": 1,
                                "reserve_usd": 0,
                                "timeout": 30,
                                "feedback": bad,
                            }
                        ],
                    },
                )
        self.assertEqual(self.log.runs(), [])
