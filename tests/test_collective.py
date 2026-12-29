"""Exercise the panel's eligibility rules and independently score a small sealed table."""

import copy
import unittest
from pathlib import Path

from bench.collective_data import normalized
from bench.verify_collective import METHODS, covers, inspect, load, verify, workers

TEAMS = [["x", "y"], ["x"], ["y"], []]
FULL = (1 << 15) - 1
PRIVATE = ((1 << 24) - 1) << 15
COST = {"cpu": 0, "wall": 0}
ROW = {
    "id": 4,
    "width": 15,
    "base": 0,
    "inputs": [[1, ["x"]], [2, ["y"]]],
    "keys": [str(i) * 64 for i in range(4)],
    "values": [[b, 0, False] for b in (0, FULL - 1, 1, FULL)],
    "pools": [[1, 2], [1], [2], [], [1, 2], [1, 2]],
    "plans": {
        m: [
            [[3], 3, "observed", None, 0],
            "insufficient",
            "insufficient",
            "insufficient",
            [[], 1, "observed", None, 0],
            [[], 1, "observed", None, 0],
        ]
        for m in METHODS
    },
}
MARKS = {
    "id": 4,
    "ids": list(range(4)),
    "hidden": 24,
    "time": COST,
    "reconstruction": COST,
    "checks": [[0, FULL - 1, 1, PRIVATE | FULL], [0, FULL - 1, 1, PRIVATE | FULL]],
}


class ArchivedPrograms(unittest.TestCase):
    def test_only_one_bounded_entry(self):
        text = "from typing import List\ndef f(xs: List[int]):\n    'note'\n    return len(xs)\n"
        self.assertEqual(normalized(text, "f"), (["xs"], "def f(xs):\n    return len(xs)\n"))
        for body in (
            "return missing(value)",
            "return value.__class__",
            "import math\n    return 1",
            "while True: pass",
        ):
            self.assertIsNone(normalized("def f(value):\n    " + body, "f"))
        self.assertIsNone(normalized(text + text, "f"))

    def test_repeated_private_fail_is_not_a_recovery(self):
        self.assertEqual(inspect(ROW, TEAMS, None)[-1], set())
        self.assertEqual(inspect(ROW, TEAMS, MARKS)[-1], {3})
        failed = copy.deepcopy(MARKS)
        for repeat in failed["checks"]:
            repeat[-1] = FULL
        self.assertEqual(inspect(ROW, TEAMS, failed)[-1], set())
        failed["checks"][1][-1] |= PRIVATE
        with self.assertRaisesRegex(ValueError, "repeats"):
            inspect(ROW, TEAMS, failed)

    def test_trial_cannot_gain_credit_by_screening_a_peer_or_repeating_a_choice(self):
        for attack in ("witness", "group", "duplicate", "pass", "donor", "boolean"):
            r = copy.deepcopy(ROW)
            plan = r["plans"]["compose"][0]
            if attack == "group":
                r["pools"][0].pop()
            if attack == "witness":
                r["plans"]["compose"][4][1] = 2
            if attack == "duplicate":
                plan[0].append(3)
            if attack == "pass":
                r["values"][2][0] = FULL
            if attack == "donor":
                plan[3] = ["guard", 1, 1]
            if attack == "boolean":
                plan[3] = False
            with self.subTest(attack=attack), self.assertRaises(ValueError):
                inspect(r, TEAMS, MARKS)


class PublicDecisions(unittest.TestCase):
    def test_concurrent_workers_charge_both_clocks(self):
        def seconds(n):
            return {"wall": n, "cpu": n}

        rows = [
            {"offset": 0, "methods": list(METHODS[:5]), "setup": seconds(1), "total": seconds(6)},
            {"offset": 2, "methods": list(METHODS[5:]), "setup": seconds(1), "total": seconds(7)},
        ]
        public = {
            "shards": rows,
            "panel": {"setup": seconds(2)},
            "time": dict.fromkeys(METHODS, seconds(1)),
            "total": seconds(13),
            "elapsed": 9,
        }
        workers(public)
        for change in ({"elapsed": 13}, {"total": seconds(9)}, {"shards": [rows[0], rows[0]]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                workers({**public, **change})

    @staticmethod
    def panel():
        folder = Path(__file__).resolve().parents[1] / "bench/results"
        return load(folder / "collective-development-public.json.gz")

    def test_pinned_tasks_and_admitted_owners(self):
        public = self.panel()
        row = public["cases"][0]
        original = row["id"]
        row["id"] = 0  # Still an ordered task number divisible by four.
        with self.assertRaisesRegex(ValueError, "task roster"):
            verify(public)
        row["id"] = original
        owners = next(names for r in public["cases"] for _, names in r["inputs"] if len(names) > 1)
        owners.pop()
        with self.assertRaisesRegex(ValueError, "task roster"):
            verify(public)

    def test_invalid_grade_roster_and_generation_metadata(self):
        public = self.panel()
        with self.assertRaisesRegex(ValueError, "grade roster"):
            verify(public, {"cases": [{"id": r["id"], "hidden": 24} for r in public["cases"]]})
        public["panel"]["recovery_model_calls"] = False
        with self.assertRaisesRegex(ValueError, "generation accounting"):
            verify(public)

    def test_method_time_covers_all_groups_with_roundoff(self):
        self.assertTrue(covers(1.0, [0.5, 0.500001]))
        self.assertFalse(covers(1.0, [0.5, 0.500002]))
        public = self.panel()
        table = verify(public)
        self.assertEqual(table["teams"]["compose"]["eligible"], 21)
        self.assertEqual(table["failed"]["compose"]["proposed"], 4)
        self.assertEqual(table["pairs"]["compose"]["eligible"], 840)
        public["time"]["compose"]["wall"] = 0
        with self.assertRaisesRegex(ValueError, "trial time exceeds method time"):
            verify(public)
