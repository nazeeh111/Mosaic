"""Check patch portfolios against direct enumeration and a real worker."""

import itertools
import json
import os
import random
import unittest
from unittest.mock import patch

from test_engine import SPEC, Project, tree

from mosaic import demonstrations
from mosaic.cli import main
from mosaic.control import drive, reproduce, resume_point
from mosaic.engine import recover
from mosaic.execution import evaluate
from mosaic.worker_mcp import _context
from mosaic.workspace import digest, git


class Packing(unittest.TestCase):
    def test_matches_all_subsets(self):
        rng = random.Random(87363)
        for _ in range(160):
            options = {
                chr(97 + i): (rng.randrange(16), rng.randrange(1, 20), rng.randrange(6))
                for i in range(rng.randrange(9))
            }
            budget = rng.randrange(40)
            costs = []
            for k in range(len(options) + 1):
                for group in itertools.combinations(options, k):
                    mask = size = loss = 0
                    for key in group:
                        a, b, c = options[key]
                        mask |= a
                        size += b
                        loss += c
                    if size <= budget:
                        costs.append((-mask.bit_count(), size, loss, k, group))
            self.assertEqual(demonstrations.choose(options, budget), (min(costs)[4], True))

    def test_work_limit_keeps_late_singletons_without_claiming_a_proof(self):
        choices = {"a": (3, 4, 1), "b": (4, 3, 2), "z": (7, 8, 0)}
        self.assertEqual(demonstrations.choose(choices, 8, work=0), (("z",), False))
        self.assertEqual(demonstrations.choose(choices, 8), (("a", "b"), True))
        self.assertEqual(demonstrations.choose(choices, 2), ((), True))
        for bad in (True, -2, 1.5, "0"):
            with self.assertRaises(ValueError):
                demonstrations.choose(choices, bad)


WORKER = r"""import ast, hashlib, json, os, subprocess
from pathlib import Path
prompt = os.environ["MOSAIC_TASK"]
assert "diff --git" not in prompt
bundle = json.loads(prompt)["resume"]["demonstrations"]
data = Path(bundle["manifest"]).read_bytes()
assert hashlib.sha256(data).hexdigest() == bundle["sha256"]
item, = json.loads(data)["patches"]
diff = Path(item["path"]).read_bytes()
assert hashlib.sha256(diff).hexdigest() == item["sha256"]
assert len(diff) == item["bytes"] == bundle["bytes"]
assert len(item["gains"]) == len(item["losses"]) == 1
assert not subprocess.check_output(["git", "status", "--porcelain"])
path = Path("code_under_test.py")
def values():
    return ast.literal_eval(path.read_text().split("return ")[1])
before = values()
subprocess.run(["git", "apply", "--check", "-"], input=diff, check=True)
subprocess.run(["git", "apply", "-"], input=diff, check=True)
after = values()
assert set((before,after)) == {(1,0,0),(0,2,0)}
combined = tuple(max(x,y) for x,y in zip(before,after))
path.write_text("def f(): return " + repr(combined) + "\n")
"""


class LiveExample(Project):
    def setUp(self):
        super().setUp()
        self.log.record("first", "attempt", tree(1))
        self.log.record("other", "attempt", tree(0, 2))
        self.report, folder = recover(self.log, budget=0)
        self.card = folder / "next.json"

    def test_preview_worker_and_recovery(self):
        args = ["--state", str(self.state)]
        with patch("mosaic.cli.emit") as output:
            self.assertEqual(
                main(args + ["reproduce", str(self.card), "--example-bytes", "2048"]), 0
            )
        preview = output.call_args.args[0]
        self.assertEqual(preview["test_processes"], 2)
        bundle = preview["demonstrations"]
        self.assertTrue(bundle["optimal"])
        self.assertEqual(bundle["covered"], preview["missing"])
        self.assertEqual(bundle["base"], preview["tree"])
        (example,) = bundle["patches"]
        witness = self.log.tree(preview["tree"])
        data = example["patch"].encode()
        self.assertEqual(len(data), bundle["bytes"])
        self.assertEqual(digest(data), example["sha256"])
        self.assertEqual(self.ws.apply(data, base=witness), self.log.tree(example["tree"]))
        small = reproduce(self.log, self.card, example_bytes=len(data) - 1)
        self.assertEqual(small["demonstrations"]["patches"], [])
        self.assertEqual(small["test_processes"], 1)
        request = [
            "run",
            "--from-next",
            str(self.card),
            "--example-bytes",
            str(len(data)),
            "--timeout",
            "60",
            "helper",
            "--",
            "{python}",
            "-c",
            WORKER,
        ]
        with patch("mosaic.cli.emit") as output:
            self.assertEqual(main(args + request), 0)
        receipt = output.call_args.args[0]
        self.assertEqual(receipt["demonstrations"]["count"], 1)
        self.assertEqual(receipt["demonstrations"]["test_processes"], 2)
        self.assertNotIn("diff --git", json.dumps(receipt))
        self.assertFalse(receipt["independent"])
        self.assertEqual(self.log.tree(receipt["terminal"]), tree(1, 2))
        result, _ = recover(self.log, budget=0)
        self.assertEqual(result["status"], "selected")
        self.assertFalse(result["new_over_failed_pool"])

    def test_private_by_default_and_bad_options_fail_before_execution(self):
        _, task = resume_point(self.log, self.card)
        self.assertNotIn("demonstrations", task)
        with patch("mosaic.control.evaluate", side_effect=AssertionError("unexpected replay")):
            for opts in ({"example_bytes": -1}, {"example_bytes": 10, "pair": True}):
                with self.assertRaises(ValueError):
                    reproduce(self.log, self.card, **opts)

    def test_rebuilds_the_same_patch_and_exposes_only_an_index_to_mcp(self):
        current, task = resume_point(self.log, self.card, example_bytes=2048)
        self.assertNotIn("diff --git", json.dumps(task))
        bundle = task["demonstrations"]
        with self.ws.worker_checkout(current) as root:
            (root / ".gitignore").write_text("!*\n!.mosaic/\n")
            info = demonstrations.stage(self.log, root, current, bundle)
            git(root, "add", ".")
            paths = git(root, "diff", "--cached", "--name-only").splitlines()
            self.assertEqual(paths, [b".gitignore"])
            self.assertEqual(info["manifest"], ".git/mosaic-examples/manifest.json")
            prompt = {
                "goal": "fix",
                "paths": list(current),
                "checks": self.ws.names,
                "requires": {},
                "resume": {**task, "demonstrations": {**info, "private": "omitted"}},
            }
            with patch.dict(os.environ, MOSAIC_ROOT=str(root), MOSAIC_TASK=json.dumps(prompt)):
                view = _context()
            self.assertEqual(view["resume"]["demonstrations"], info)
            self.assertNotIn("private", json.dumps(view))
            self.assertEqual(digest((root / info["manifest"]).read_bytes()), info["sha256"])
        with self.ws.worker_checkout(current) as root:
            bundle["patches"][0]["sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "changed example"):
                demonstrations.stage(self.log, root, current, bundle)

    def test_worker_eol_conversion_blocks_dispatch_even_when_git_accepts_the_patch(self):
        (self.repo / ".gitattributes").write_text("code_under_test.py text eol=crlf\n")
        git(self.repo, "add", ".gitattributes")
        git(
            self.repo,
            "-c",
            "user.name=Tests",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "Set worker line endings",
        )
        log = self.create(self.root / "line-endings", SPEC)
        log.record("first", "before", tree(1))
        log.record("second", "before", tree(0, 2))
        _, folder = recover(log, budget=0)
        with self.assertRaisesRegex(ValueError, "worker Git settings"):
            resume_point(log, folder / "next.json", example_bytes=4096)
        self.assertFalse(log.runs())
        _, task = resume_point(log, folder / "next.json")
        self.assertNotIn("demonstrations", task)

    def test_drift_in_an_example_blocks_the_worker(self):
        def unstable(ws, program, **kwargs):
            run = evaluate(ws, program, **kwargs)
            if digest(program) != self.report["tree"]:
                run["checks"]["z"] = False
                run["passed"] &= ~4
            return run

        with (
            patch("mosaic.control.evaluate", unstable),
            patch("mosaic.cli.capture") as capture,
        ):
            code = main(
                [
                    "--state",
                    str(self.state),
                    "run",
                    "--from-next",
                    str(self.card),
                    "--example-bytes",
                    "2048",
                    "stale",
                    "--",
                    "expensive",
                ]
            )
            self.assertNotEqual(code, 0)
            capture.assert_not_called()
        self.assertFalse(self.log.runs())
        with self.assertRaisesRegex(ValueError, "superseded"):
            resume_point(self.log, self.card)

    def test_team_shares_just_with_the_resumed_agent(self):
        plan = {
            "reserve_usd": 0,
            "search_budget": 0,
            "agents": [
                {
                    "name": "worker",
                    "timeout": 60,
                    "limit": 1,
                    "reserve_usd": 0,
                    "argv": ["{python}", "-c", WORKER],
                    "example_bytes": 2048,
                }
            ],
        }
        history = drive(self.log, plan)["history"]
        self.assertEqual(history[0]["exit"], 0)
        self.assertEqual(history[0]["demonstrations"]["count"], 1)
        self.assertEqual(history[-1]["status"], "selected")
