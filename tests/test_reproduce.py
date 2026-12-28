"""A worker can replay a gap and see what each measured alternative costs."""

import itertools
import json
import unittest
from unittest.mock import patch

from test_engine import SPEC, Project, tree

from mosaic.audit import audit
from mosaic.cli import main
from mosaic.control import drive, resume_point
from mosaic.engine import recover, verify
from mosaic.workspace import digest


class ReproduceTests(Project):
    def test_a_cheaper_retry_cannot_start_a_worker_over_a_known_solution(self):
        self.log.record("one", "end", tree(1))
        self.log.record("two", "end", tree(0, 2))
        answer = verify(self.log, tree(1, 2))
        self.assertTrue(answer["passed"])
        _, folder = recover(self.log, budget=0)
        self.assertTrue(audit(self.log, folder / "report.json")["consistent"])
        with self.assertRaisesRegex(ValueError, answer["tree"]):
            resume_point(self.log, folder / "next.json")
        plan = {
            "agents": [
                {
                    "name": "expensive",
                    "argv": ["{python}", "-c", "pass"],
                    "reserve_usd": 1,
                    "limit": 1,
                    "timeout": 10,
                }
            ],
            "reserve_usd": 1,
            "search_budget": 0,
        }
        with (
            patch("mosaic.control.capture", side_effect=AssertionError("started a worker")),
            self.assertRaisesRegex(ValueError, answer["tree"]),
        ):
            drive(self.log, plan)
        self.assertEqual(self.log.runs(), [])

    def test_reproduces_full_witness_and_links_competing_program(self):
        self.log.record("one", "end", tree(1))
        self.log.record("two", "end", tree(0, 2))
        report, folder = recover(self.log, budget=0)
        card = folder / "next.json"
        saved = json.loads(card.read_bytes())
        old = self.log.runs()
        dirty = self.repo / SPEC["paths"][0]
        dirty.write_text("old work")
        with patch("mosaic.cli.emit") as output:
            self.assertEqual(main(saved["reproduce"][1:]), 0)
        response = output.call_args.args[0]
        self.assertEqual(response["status"], "reproduced")
        self.assertEqual(response["tree"], saved["tree"])
        self.assertEqual(response["scope"], "observed")
        self.assertEqual(response["test_processes"], 1)
        self.assertEqual(response["recovery_model_calls"], 0)
        seq, event = self.log.previous(saved["tree"], report["fingerprint"])
        self.assertEqual(response["evidence"], seq)
        self.assertGreater(seq, report["confirmations"][-1]["evidence"])
        self.assertEqual(event["checks"], response["checks"])
        self.assertEqual(self.log.runs(), old)
        self.assertEqual(dirty.read_text(), "old work")
        self.assertEqual(response["contrast"], saved["contrast"])
        choice = response["contrast"]
        self.assertEqual(choice["check"], saved["missing"][0])
        self.assertEqual(choice["lower"], 1)
        self.assertEqual(choice["upper"], 1)
        alt = choice["alternative"]
        self.assertTrue(response["examples"]["minimum_cardinality"])
        self.assertEqual(response["examples"]["by_tree"], {alt["tree"]: saved["missing"]})
        _, live = resume_point(self.log, card)
        self.assertEqual(live["examples"], response["examples"])
        self.assertEqual(alt["gains"], saved["missing"])
        self.assertEqual(alt["unmeasured"], [])
        self.assertEqual(len(alt["losses"]), 1)
        self.assertIn(alt["losses"][0], saved["preserve"])
        self.assertEqual(self.log.previous(alt["tree"], report["fingerprint"])[0], alt["evidence"])
        self.assertEqual(alt["tree"], digest(tree(0, 2) if saved["missing"] == ["y"] else tree(1)))
        self.assertTrue(audit(self.log, folder / "report.json")["consistent"])
        saved["contrast"]["upper"] = 0
        card.write_text(json.dumps(saved))
        with self.assertRaisesRegex(ValueError, "handoff"):
            resume_point(self.log, card)

    def test_custom_focus_cannot_select_a_preserved_check_or_launch_a_worker(self):
        from mosaic.control import reproduce

        report, folder = recover(self.log, budget=0)
        card = folder / "next.json"
        with patch("mosaic.execution.execute", side_effect=AssertionError("invalid request")):
            for name in ("z", "invented", ""):
                with self.assertRaisesRegex(ValueError, "missing"):
                    reproduce(self.log, card, name)
        result = reproduce(self.log, card, "y")
        self.assertEqual(result["scope"], "enumerated")
        self.assertEqual(result["contrast"]["check"], "y")
        self.assertEqual(result["contrast"]["status"], "not_observed")
        self.assertIsNone(result["contrast"]["alternative"])
        self.assertFalse(result["checks"]["x"])
        self.assertFalse(result["checks"]["y"])
        self.assertTrue(result["checks"]["z"])
        self.assertEqual(result["tree"], report["tree"])
        self.log.record("later", "intermediate", tree(1))
        with self.assertRaisesRegex(ValueError, "superseded"):
            reproduce(self.log, card)

    def test_legacy_cards_are_readable_without_rewriting_them(self):
        from mosaic.control import reproduce
        from mosaic.engine import handoff

        self.log.record("one", "end", tree(1))
        report, _ = recover(self.log, budget=0)
        del report["handoff_version"]
        old = self.state / "results" / digest(report)[:20]
        old.mkdir()
        legacy = handoff(self.log, report)
        self.assertNotIn("contrast", legacy)
        self.assertNotIn("reproduce", legacy)
        (old / "witness.patch").write_bytes(self.ws.patch(tree(1)))
        (old / "report.json").write_text(json.dumps(report))
        card = old / "next.json"
        card.write_text(json.dumps(legacy))
        self.log.publish(old.name)
        self.assertEqual(reproduce(self.log, card)["contrast"]["check"], "y")
        self.assertEqual(json.loads(card.read_bytes()), legacy)


class BoundsTests(unittest.TestCase):
    def test_an_example_cover_can_beat_greedy_without_a_pass_for_the_primary_gap(self):
        from mosaic.diagnosis import examples

        # Taking abcd first requires two more examples. abe and cdf suffice.
        names = list("abcdefg")
        task = {"witness": 0, "missing": names}
        trace = [
            {"tree": str(i), "mask": i, "passed": p, "unknown": 64}
            for i, p in enumerate((0, 15, 19, 44, 63, None))
        ]
        answer = examples(trace, names, task, lambda m: m != 4)
        self.assertEqual(answer["by_tree"], {"2": list("abe"), "3": list("cdf")})
        self.assertTrue(answer["minimum_cardinality"])

    def test_example_cover_against_exhaustive_tree_subsets(self):
        from mosaic.diagnosis import examples

        names = list("abc")
        for scores in itertools.product(range(8), repeat=4):
            trace = [{"tree": str(i), "mask": i, "passed": p} for i, p in enumerate(scores)]
            answer = examples(trace, names, {"missing": names, "witness": 0}, lambda m: True)
            provided = {n for i, n in enumerate(names) if any(p & (1 << i) for p in scores)}
            found = []
            for tree_id, obligations in answer["by_tree"].items():
                self.assertTrue(obligations)
                for name in obligations:
                    self.assertTrue(scores[int(tree_id)] & (1 << names.index(name)))
                found.extend(obligations)
            self.assertEqual(sorted(found), sorted(provided))
            expected = min(
                size
                for size in range(5)
                for subset in itertools.combinations(scores, size)
                if all(any(p & (1 << names.index(n)) for p in subset) for n in provided)
            )
            self.assertTrue(answer["minimum_cardinality"])
            self.assertEqual(len(answer["by_tree"]), expected)

    def test_compare_every_completion_with_an_independent_minimum(self):
        from mosaic.diagnosis import contrast

        # A witness passes a,b. Alternatives have three possible measurements
        # per check. An unmeasured c must never become a claimed gain.
        seen = set()
        names = ["a", "b", "c"]
        task = {"preserve": names[:2], "missing": ["c"], "incompatible": ["c"], "witness": 0}
        rows = [(p, d) for p in range(8) for d in range(8) if not p & d and p | d != 7]
        for left, right in itertools.product(rows, repeat=2):
            trace = [
                {"tree": str(m), "mask": m, "evidence": m + 1, "passed": p, "unknown": u}
                for m, (p, u) in enumerate([(3, 0), left, right])
            ]
            result = contrast(trace, names, task, lambda _: True)
            seen.add(result["status"])
            options = [
                [x for x in range(8) if x & p == p and x | d | p == d | p] for p, d in (left, right)
            ]
            costs = []
            for completion in itertools.product(*options):
                values = [(3 & ~x).bit_count() for x in completion if x & 4]
                costs.append(min(values) if values else float("inf"))
            self.assertEqual(
                min(costs), float("inf") if result["lower"] is None else result["lower"]
            )
            self.assertEqual(
                max(costs), float("inf") if result["upper"] is None else result["upper"]
            )
            choice = result["alternative"]
            if choice is not None:
                self.assertTrue(trace[int(choice["tree"])]["passed"] & 4)
                self.assertEqual(result["upper"], len(choice["losses"]) + len(choice["unmeasured"]))
        self.assertEqual(seen, {"observed", "not_observed", "unmeasured"})

    def test_resolutions_and_requirements_filter_the_alternatives(self):
        from mosaic.diagnosis import contrast

        task = {"preserve": ["a"], "missing": ["b"], "incompatible": ["b"], "witness": 0}
        trace = [
            {"tree": "base", "mask": 0, "passed": 1},
            {"tree": "skipped", "mask": 1, "passed": 0, "unknown": 2},
            {"tree": "skipped", "mask": 1, "passed": 0},
            {"tree": "invalid", "mask": 2, "passed": 2, "evidence": 4},
            {"tree": "error", "mask": 4, "passed": None},
        ]
        result = contrast(trace, ["a", "b"], task, lambda m: m != 2)
        self.assertEqual(result["status"], "not_observed")
        self.assertIsNone(result["alternative"])
