"""Exercise the panel's eligibility rules and independently score a small sealed table."""

import copy
import unittest

from bench.collective_data import normalized
from bench.verify_collective import METHODS, inspect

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
        for attack in ("witness", "group", "duplicate", "pass", "donor"):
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
            with self.subTest(attack=attack), self.assertRaises(ValueError):
                inspect(r, TEAMS, MARKS)
