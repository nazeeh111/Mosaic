"""Localize one remaining behavior using only pairs that were actually executed."""

import itertools
import json
import unittest
from unittest.mock import patch

from test_engine import SPEC, Project, tree

from mosaic.cli import main
from mosaic.control import reproduce
from mosaic.diagnosis import isolate
from mosaic.engine import recover
from mosaic.execution import evaluate
from mosaic.workspace import digest


def rows(*scores):
    return [{"tree": str(i), "mask": i, "passed": s} for i, s in enumerate(scores)]


class MatchTests(unittest.TestCase):
    def test_minimize_loss_before_edits_and_allow_moving_from_the_witness(self):
        task = {"witness": 0, "preserve": ["x", "z"], "missing": ["y"]}
        # A short move from the witness breaks both x and z.
        # Another measured program keeps x and z and is one change from yz.
        trace = rows(5, 2, 0, 5, 0, 0, 0, 6)
        match = isolate(trace, list("xyz"), task, lambda m: True, "y")
        self.assertEqual(match, (trace[3], trace[7]))
        trace[3]["unknown"] = 2
        self.assertEqual(
            isolate(trace, list("xyz"), task, lambda m: True, "y"), (trace[0], trace[7])
        )
        trace[7]["unknown"] = 1
        self.assertIsNone(isolate(trace, list("xyz"), task, lambda m: m != 1, "y"))
        trace.append({"tree": "1", "mask": 1, "passed": None})
        self.assertIsNone(isolate(trace, list("xyz"), task, lambda m: True, "y"))

    def test_exhaustive_endpoints(self):
        task = {"witness": 0, "preserve": ["x"], "missing": ["y", "z"]}
        names = list("xyz")
        for scores in itertools.product(range(7), repeat=4):
            trace = rows(1, *scores)
            match = isolate(trace, names, task, lambda _: True, "y")

            def score(left, right):
                i, j = left["mask"], right["mask"]
                return (
                    int(not right["passed"] & 1),
                    len(
                        {k for k in range(3) if i & (1 << k)}
                        ^ {k for k in range(3) if j & (1 << k)}
                    ),
                    i.bit_count(),
                    i,
                    j,
                )

            best = min(
                (score(a, b) for a in trace for b in trace if a["passed"] == 1 and b["passed"] & 2),
                default=None,
            )
            self.assertEqual(score(*match) if match else None, best)


class PairTests(Project):
    def test_pair_replays_both_endpoints_against_the_same_contract(self):
        self.log.record("one", "end", tree(1))
        self.log.record("two", "end", tree(0, 2))
        report, folder = recover(self.log, budget=0)
        card = folder / "next.json"
        saved = card.read_bytes()
        with patch("mosaic.cli.emit") as output:
            self.assertEqual(main([*json.loads(saved)["reproduce"][1:], "--pair"]), 0)
        receipt = output.call_args.args[0]
        pair = receipt["pair"]
        self.assertEqual(receipt["test_processes"], 2)
        self.assertEqual(pair["before"]["evidence"], receipt["evidence"])
        self.assertEqual(pair["before"]["tree"], report["tree"])
        self.assertEqual(pair["gains"], receipt["missing"])
        self.assertEqual(len(pair["losses"]), 1)
        self.assertEqual(len(pair["add"]), 1)
        self.assertEqual(len(pair["remove"]), 1)
        start = self.log.tree(pair["before"]["tree"])
        end = self.ws.apply(pair["patch"].encode(), base=start)
        self.assertEqual(digest(end), pair["after"]["tree"])
        self.assertEqual(
            self.log.previous(digest(end), report["fingerprint"])[0], pair["after"]["evidence"]
        )
        self.assertEqual(saved, card.read_bytes())
        self.assertNotIn("pair", reproduce(self.log, card))

    def test_replays_a_shorter_transition_away_from_the_witness(self):
        spec = {**SPEC, "paths": [*SPEC["paths"], "context.txt"]}
        ledger = self.create(self.repo / "paired", spec)
        witness = tree(1) | {"context.txt": None}
        before = tree(1) | {"context.txt": "other work"}
        after = tree(0, 2) | {"context.txt": "other work"}
        ledger.record("one", "first", witness)
        ledger.record("one", "later", before)
        ledger.record("two", "end", after)
        report, folder = recover(ledger, budget=0)
        result = reproduce(ledger, folder / "next.json", "y", pair=True)
        pair = result["pair"]
        self.assertEqual(report["tree"], digest(witness))
        self.assertEqual(pair["before"]["tree"], digest(before))
        self.assertEqual(pair["after"]["tree"], digest(after))
        self.assertEqual(result["test_processes"], 3)
        self.assertLess(result["evidence"], pair["before"]["evidence"])
        self.assertLess(pair["before"]["evidence"], pair["after"]["evidence"])
        self.assertEqual(len(pair["add"]) + len(pair["remove"]), 2)
        self.assertNotIn("context.txt", pair["patch"])
        self.assertEqual(ledger.ws.apply(pair["patch"].encode(), base=before), after)

    def test_reject_alternative_that_flipped_a_verdict(self):
        self.log.record("one", "end", tree(1))
        self.log.record("two", "end", tree(0, 2))
        report, folder = recover(self.log, budget=0)

        def unstable(ws, program, **kwargs):
            return evaluate(ws, program if digest(program) == report["tree"] else tree(), **kwargs)

        with (
            patch("mosaic.control.evaluate", side_effect=unstable),
            self.assertRaisesRegex(ValueError, "pair no longer reproduces"),
        ):
            reproduce(self.log, folder / "next.json", pair=True)
        with self.assertRaisesRegex(ValueError, "contrary evidence"):
            reproduce(self.log, folder / "next.json")

    def test_no_demonstration_runs_only_the_witness(self):
        _, folder = recover(self.log, budget=0)
        result = reproduce(self.log, folder / "next.json", pair=True)
        self.assertIsNone(result["pair"])
        self.assertEqual(result["test_processes"], 1)
