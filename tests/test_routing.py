import itertools
import random
import unittest

from mosaic.routing import Router


def record(i, outcomes):
    return {
        "task": str(i),
        "family": "x",
        "outcomes": {k: {"passed": p, "usd": cost} for k, (p, cost) in outcomes.items()},
    }


class RoutingTests(unittest.TestCase):
    def test_condition_on_observed_expense(self):
        rows = [
            record(1, {"a": (False, 0.1), "b": (True, 0.05), "c": (False, 0.05)}),
            record(2, {"a": (False, 1.0), "b": (False, 0.05), "c": (True, 0.05)}),
        ]
        policy = Router(rows)
        for v, expected in ((0.1, "b"), (1.0, "c")):
            r = policy.advise(["a", "b", "c"], failed={"a": v})
            self.assertEqual(r["next"], expected)
            self.assertNotIn("a", r["order"])
        self.assertIsNone(policy.advise(["a", "b", "c"], loss_usd=0.01)["next"])

    def test_no_false_negatives_from_unobserved_arms(self):
        r = Router([record(1, {"a": (False, 0.1)}), record(2, {"b": (True, 0.01)})])
        v = r.advise(["b"], failed={"a": 0.2})
        self.assertEqual(v["reason"], "no_common_history")
        with self.assertRaises(ValueError):
            r.advise(["a"], task="1")
        with self.assertRaises(ValueError):
            Router([record(1, {}), record(1, {})])

    def test_against_all_ordered_continuations(self):
        rng = random.Random(922)
        arms = ["one", "two", "three", "four", "five"]
        for i in range(30):
            rows = [
                record(n, {a: (rng.random() < 0.4, rng.random()) for a in arms}) for n in range(17)
            ]
            reserves = {a: rng.randrange(1, 4) for a in arms}
            price = rng.random() * 4
            remaining = rng.randrange(2, 9)
            chosen = Router(rows).advise(
                arms, loss_usd=price, horizon=3, reserves=reserves, remaining=remaining
            )

            def value(order, rows=rows, price=price):
                total = 0
                for row in rows:
                    for name in order:
                        result = row["outcomes"][name]
                        total -= result["usd"]
                        if result["passed"]:
                            total += price
                            break
                return total / len(rows)

            best = max(
                value(order)
                for n in range(4)
                for order in itertools.permutations(arms, n)
                if sum(reserves[a] for a in order) <= remaining
            )
            self.assertAlmostEqual(value(chosen["order"]), best)
            self.assertAlmostEqual(
                chosen["forecast_success"] * price - chosen["forecast_cost_usd"], best
            )
            self.assertLessEqual(sum(reserves[a] for a in chosen["order"]), remaining)
