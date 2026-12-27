import itertools
import random
import unittest

from mosaic.portfolio import Plan, Trial, plan


class PortfolioTests(unittest.TestCase):
    def test_minimum_loss_against_explicit_permutations(self):
        rng = random.Random(121)
        agents = ("one", "two", "three")
        for _ in range(30):
            history = [
                {
                    a: [
                        Trial(bool(rng.randrange(2)), rng.random(), rng.randrange(120))
                        for _ in range(rng.randint(2, 4))
                    ]
                    for a in agents
                }
                for _ in range(8)
            ]
            loss, rate = rng.random() * 4, rng.random() * 0.01

            def objective(seq, history=history, rate=rate, loss=loss):
                total = 0
                for row in history:
                    samples = itertools.product(
                        *(itertools.permutations(row[a]) for a in sorted(set(seq)))
                    )
                    rates = []
                    for sample in samples:
                        queues = {k: iter(v) for k, v in zip(sorted(set(seq)), sample, strict=True)}
                        cost = 0
                        for action in seq:
                            t = next(queues[action])
                            cost += t.usd + rate * t.seconds
                            if t.passed:
                                break
                        else:
                            cost += loss
                        rates.append(cost)
                    total += sum(rates) / len(rates)
                return total

            options = [(), *((a,) for a in agents), *itertools.product(agents, repeat=2)]
            scores = {s: objective(s) for s in options}
            fitted = plan(history, agents, loss_usd=loss, second_usd=rate)
            for name in ("fixed", "switch"):
                p = fitted[name]
                seq = tuple(x for x in (p.first, p.second) if x)
                legal = [s for s in options if name == "fixed" or len(s) == len(set(s))]
                self.assertAlmostEqual(scores[seq], min(scores[s] for s in legal), places=9)

    def test_repeat_is_a_new_trial(self):
        history = [{"a": [Trial(False, 0.2, 3), Trial(True, 0.2, 5)], "b": [Trial(False, 0.3, 0)]}]
        choices = plan(history, ["a", "b"], loss_usd=1)
        self.assertEqual(choices["fixed"], Plan("a", "a"))
        self.assertEqual(choices["switch"], Plan("a"))
        self.assertEqual(
            plan(history, ["a", "b"], loss_usd=1, limits={"a": 1, "b": 1})["fixed"], Plan("a")
        )
        self.assertEqual(
            plan(history, ["a", "b"], loss_usd=1, reserve={"a": 1, "b": 1}, remaining=1)["fixed"],
            Plan("a"),
        )
        with self.assertRaises(ValueError):
            plan(history, ["a", "missing"], loss_usd=1)

    def test_elapsed_condition_is_applied_only_after_failure(self):
        samples = []
        for i in range(48):
            short = i % 2 == 0
            samples.append(
                {
                    "x": [Trial(i % 3 == 0, 0.01, 1 if short else 50)],
                    "left": [Trial(short and i % 3 != 0, 0.40, 10)],
                    "right": [Trial(not short and i % 3 != 0, 0.4, 10)],
                }
            )
        forecast = plan(samples, ["x", "left", "right"], loss_usd=3)
        rule = forecast["duration"]
        self.assertEqual(rule.first, forecast["fixed"].first)
        self.assertEqual(rule.first, "x")
        self.assertEqual(rule.after_failure(None), rule.second)
        self.assertEqual(rule.after_failure(1), "left")
        self.assertEqual(rule.after_failure(50), "right")

    def test_no_price_no_assumption(self):
        for invalid in (-1, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                Trial(True, invalid, 1)
            with self.assertRaises(ValueError):
                Trial(False, 0, invalid)
        self.assertEqual(plan([{"x": [Trial(True, 1, 2)]}], ["x"], loss_usd=1)["fixed"], Plan(None))
