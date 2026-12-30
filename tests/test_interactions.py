"""Check the proposed experiment against ground truth independent of the planner."""

import itertools
import random
import unittest

from mosaic.conjunctions import matches, propagate, rules
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.interactions import MAX_AXES, Experiment, columns, consensus, schedule


def panel(n):
    # Isolate edits by unchanged context. Long consecutive replacements
    # are one edit in the normal diff, irrespective of their line count.
    base = {"options.py": "".join(f"# option {i}\nx{i} = 0\n" for i in range(n))}
    return Space(base, [{"options.py": base["options.py"].replace("= 0", "= 1")}])


def axes(n):
    return tuple(1 << i for i in range(n))


def evaluate(rules, mask):
    """A four-bit table stores verdicts on 00, 01, 10 and 11."""
    result = 0
    for t, (i, j, values) in enumerate(rules):
        index = 2 * ((mask >> i) & 1) + ((mask >> j) & 1)
        result |= ((values >> index) & 1) << t
    return result


class InteractionTests(unittest.TestCase):
    def test_unique_disagreements_and_program_bound(self):
        for n in range(2, MAX_AXES + 1):
            c = columns(n)
            differences = {a ^ b for a, b in itertools.combinations(c, 2)}
            self.assertNotIn(0, differences)
            self.assertEqual(len(differences), n * (n - 1) // 2)
            rows = list(schedule(axes(n)))
            self.assertLessEqual(len(rows) + 1, 32)
            for a, b in zip(rows[1::2], rows[2::2], strict=True):
                self.assertEqual(a ^ b, (1 << n) - 1)

    def test_every_distinct_truth_table_can_be_identified(self):
        # Two constants, two unary functions per variable and ten genuine
        # binary functions per unordered pair. No fitting code is used here.
        for n in (2, 3, 5, 16, 32, MAX_AXES):
            all_rows = [0, *schedule(axes(n))]
            seen = set()
            for i, j in itertools.combinations(range(n), 2):
                slots = [2 * ((m >> i) & 1) + ((m >> j) & 1) for m in all_rows]
                for table in range(16):
                    seen.add(bytes((table >> k) & 1 for k in slots))
            self.assertEqual(len(seen), 2 + 2 * n + 10 * n * (n - 1) // 2)

    def test_match_brute_force_on_all_three_way_combinations_of_tables(self):
        variables = axes(3)
        trials = {0, *schedule(variables)}
        for tables in itertools.product(range(16), repeat=3):
            rules = [
                (i, j, v)
                for (i, j), v in zip(itertools.combinations(range(3), 2), tables, strict=True)
            ]
            expected = {x for x in range(8) if evaluate(rules, x) == 7}
            partial = {m: evaluate(rules, m) for m in trials}
            covered, result = consensus(variables, partial, 7)
            if covered != 7:
                self.assertFalse(expected, tables)
                continue
            if result is None:
                self.assertFalse(expected, tables)
            else:
                self.assertIn(result[0], expected, tables)

    def test_larger_mixed_relations_need_no_submitted_success(self):
        for n in (6, 12, 24, 32, 64, 96):
            s = panel(n)
            design = Experiment.plan(s)
            self.assertEqual(len(design.axes), n)
            rng = random.Random(n)
            pairs = list(range(n))
            rng.shuffle(pairs)
            rules = [
                (a, b, rng.choice([2, 4])) for a, b in zip(pairs[::2], pairs[1::2], strict=True)
            ]
            desired = sum(1 << (a if v == 4 else b) for a, b, v in rules)
            # Extra constraints include equality, implications and disjunction.
            for _ in range(n):
                i, j = rng.sample(range(n), 2)
                options = [v for v in range(1, 16) if evaluate([(i, j, v)], desired)]
                rules.append((i, j, rng.choice(options)))
            target = (1 << len(rules)) - 1
            rows = {m: evaluate(rules, m) for m in (0, s.full)}
            for _ in range(len(design.trials) + 1):
                step = design.propose(s, rows, {}, set(rows), target)
                self.assertIsNotNone(step, n)
                m, _ = step
                self.assertNotIn(m, rows)
                rows[m] = evaluate(rules, m)
                if rows[m] == target:
                    break
            self.assertIn(desired, rows, n)

    def test_signed_rules_agree_with_independent_enumeration(self):
        for n in range(3, 8):
            options = rules(n)
            for mask in range(1 << n):
                expected = 0
                number = 0
                for size in (1, 2, 3):
                    for group in itertools.combinations(range(n), size):
                        index = sum(((mask >> i) & 1) << k for k, i in enumerate(group))
                        expected |= 1 << (number + index)
                        number += 1 << size
                self.assertEqual(matches(options, mask), expected)
        choices = rules(3)
        # The first check needs the first change. The second needs its
        # absence or the second change. The third has the next such choice.
        self.assertEqual(propagate(choices, {2, 1 | 8, 4 | 32}), (7, 0, {2, 8, 32}))
        self.assertIsNone(propagate(choices, {2, 1}))

    def test_no_initial_progress_then_three_changes_are_needed(self):
        s = panel(12)
        names = list("abcd")
        wanted = [(0, 4, 8), (1, 9, 5), (2, 6, 10), (3, 11, 7)]

        def run(budget, previous=()):
            def check(tree, role):
                source = tree["options.py"]
                got = sum(1 << i for i in range(12) if f"\nx{i} = 1\n" in source)
                v = sum(
                    1 << i
                    for i, (a, b, c) in enumerate(wanted)
                    if got & (1 << a) and not got & (1 << b) and got & (1 << c)
                )
                return {"passed": v, "cached": role == "search" and source in previous}

            return solve(s, names, check, method="adaptive", budget=budget, interactions=True)

        full = run(32)
        self.assertEqual([r["passed"] for r in full["trace"][:2]], [0, 0])
        self.assertEqual(full["status"], "recovered")
        self.assertTrue(any(r["decision"].get("arm") == "discriminate" for r in full["trace"]))
        prefix = run(6)
        prior = [s.render(r["mask"])["options.py"] for r in prefix["trace"]]
        again = run(26, prior)
        self.assertEqual([r["tree"] for r in full["trace"]], [r["tree"] for r in again["trace"]])
        self.assertEqual(full["attempts"], prefix["attempts"] + again["attempts"])

    def test_empty_or_unsatisfiable_measurements_never_accept_predictions(self):
        s = panel(6)
        for answer in (0, None):

            def check(tree, role, value=answer):
                return {"passed": 0 if role in ("base", "input") else value}

            r = solve(s, list("abc"), check, method="intervene", budget=12)
            self.assertIsNone(r["winner"])
            self.assertLessEqual(r["attempts"], 12)

    def test_compact_tie_uses_less_source_and_preserves_the_old_order_for_replay(self):
        original = "memo=none\ncopy=0\nemit=0\n"
        long = "memo=always_override"
        a = original.replace("copy=0", "copy=1")
        b = original.replace("memo=none", long).replace("emit=0", "emit=1")
        s = Space({"service": original}, [{"service": a}, {"service": b}])

        def check(tree, role):
            data = tree["service"]
            return {
                "passed": int("emit=1" in data or long in data)
                + 2 * int("copy=1" in data and long not in data)
            }

        for compact in (False, True):
            r = solve(s, ["emits", "copies"], check, method="separate", compact=compact, budget=1)
            self.assertEqual(r["winner"] is not None, compact)
            self.assertEqual(r["attempts"], 1)
        self.assertEqual(s.render(r["winner"])["service"], a.replace("emit=0", "emit=1"))

    def test_mixed_versions_use_atomic_swaps(self):
        s = Space({"f": "a=0\nb=0\nc=0\n"}, [{"f": "a=1\nb=1\nc=1\n"}, {"f": "a=2\nb=2\nc=2\n"}])
        exp = Experiment.plan(s)
        self.assertEqual(len(exp.axes), 3)
        self.assertNotEqual(exp.origin, 0)
        for trial in exp.trials:
            self.assertTrue(s.valid(trial))
            self.assertNotIn("=0", s.render(trial)["f"])

    def test_constraints_stay_together_and_deferred_verdicts_are_ignored(self):
        s = panel(5)
        s.needs.append((1, 2))
        exp = Experiment.plan(s)
        self.assertIn(3, exp.axes)
        self.assertTrue(all(s.valid(m) for m in exp.trials))
        first = exp.propose(s, {0: 0, s.full: 0}, {}, {0, s.full}, 7)
        again = exp.propose(s, {0: 0, s.full: 7}, {s.full: 7}, {0, s.full}, 7)
        self.assertEqual(first, again)
        self.assertEqual(first[1]["arm"], "distinguish")
        self.assertIsNone(Experiment.plan(panel(1)))
        self.assertIsNone(Experiment.plan(panel(97)))
