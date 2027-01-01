"""Independent closure under min/max, without using the interpolation algorithm."""

import itertools
import unittest
from itertools import product

from mosaic.lattice import Bounds, Conflict, fit, fit_signs


def closure(points):
    pool = set(zip(*points, strict=True))
    while True:
        old = len(pool)
        pool.update(
            tuple(op(a, b) for a, b in zip(x, y, strict=True))
            for x, y in itertools.combinations(tuple(pool), 2)
            for op in (min, max)
        )
        if old == len(pool):
            return pool


class Lattices(unittest.TestCase):
    def conflict(self, result, i, j):
        self.assertIsInstance(result, Conflict)
        self.assertEqual((result.at_least, result.at_most), (i, j))

    def test_all_two_example_ternary_systems_across_three_workers(self):
        points = list(product(range(3), repeat=3))
        functions = closure(points)
        self.assertEqual(len(functions), 18)
        systems = conflicts = 0
        for a, b in itertools.combinations_with_replacement(range(len(points)), 2):
            for x, y in product(range(3), repeat=2):
                systems += 1
                model = fit([(points[a], x), (points[b], y)])
                matches = [f for f in functions if f[a] == x and f[b] == y]
                if not matches:
                    conflicts += 1
                    self.assertIsInstance(model, Conflict)
                    self.assertEqual(
                        model.at_least == model.at_most, x not in points[a] or y not in points[b]
                    )
                    i, j = (a, b)[model.at_least], (a, b)[model.at_most]
                    lower, upper = (x, y)[model.at_least], (x, y)[model.at_most]
                    self.assertFalse(any(f[i] >= lower and f[j] <= upper for f in functions))
                    continue
                self.assertIsInstance(model, Bounds)
                reachable = list(zip(*matches, strict=True))
                self.assertIn(tuple(map(min, reachable)), matches)
                self.assertIn(tuple(map(max, reachable)), matches)
                for values, possible in zip(points, reachable, strict=True):
                    if model.predict(values) != (min(possible), max(possible)):
                        self.fail((a, b, x, y, model, values, possible))
        self.assertEqual(systems, 3402)
        self.assertGreater(conflicts, 0)

    def test_empty_cells_duplicate_columns_and_single_example_conflict(self):
        self.assertEqual(fit_signs([(1, 0), (2, 0)], [0, 2]).predict([2, 4]), (4, 4))
        # The first cell conflicts with the last one. Prefer the two cells
        # in the second example, which conflict without using the first.
        conflict = fit_signs([(0b111, 0b100), (0b100, 0b000)], [1, 2])
        self.conflict(conflict, 1, 2)
        self.conflict(fit_signs([(0b011, 0b001), (0, 0)], [0, 2, 1]), 0, 0)
        self.conflict(fit_signs([(3, 1), (1, 0)], [2]), 1, 0)
        bounds = fit([((0, 0, 1), 1), ((1, 1, 1), 1)])
        self.assertEqual(bounds.predict([1, 0, 1]), (1, 1))
        self.assertEqual(bounds.predict([1, 0, 0]), (0, 1))

    def test_no_formula_can_monotonically_reverse_the_only_distinction(self):
        self.conflict(fit([([4, 2], 2), ([3, 1], 3)]), 1, 0)
        self.conflict(fit([([0, 2, 4], 3)]), 0, 0)
        for bad in [
            [],
            [([], 0)],
            [([2], 2), ([1, 2], 2)],
            [([True, 2], 2)],
            [([float("inf")], 3.0)],
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                fit(bad)
        for cols, widths in [
            ([], [1]),
            ([(2, 0)], [1]),
            ([(1, 2)], [2]),
            ([(True, 0)], [1]),
            ([(1, 0)], [-1, 2]),
            ([(1, 0)], [2049]),
        ]:
            with self.subTest(cols=cols, widths=widths), self.assertRaises(ValueError):
                fit_signs(cols, widths)

    def test_ambiguity_is_useful_even_when_both_endpoints_can_be_wrong(self):
        pair = fit([([False, True, True], True), ([False, False, True], False)])
        self.assertEqual(pair.predict([True, False, True]), (False, True))
        self.assertEqual(pair.predict([True, True, True]), (True, True))
        self.assertIs(pair.simplest_bound.lower, True)
        with self.assertRaises(ValueError):
            pair.predict([True])

    def test_exact_next_worker_requirement_independently_of_primary_solver(self):
        # Enumerate every possible third worker as well as every possible
        # training set on two old workers. Compute the oracle by closure.
        domain = list(product(range(3), repeat=3))
        functions = closure(domain)
        attainable = {
            (first, second): {(f[i], f[j]) for f in functions}
            for i, first in enumerate(domain)
            for j, second in enumerate(domain)
        }
        calls = 0
        for rows in product(product(range(3), repeat=2), repeat=2):
            for targets in product(range(3), repeat=2):
                outcome = fit(list(zip(rows, targets, strict=True)))
                if not isinstance(outcome, Conflict):
                    continue
                for x, y in product(range(3), repeat=2):
                    calls += 1
                    missing = outcome.contribution.misses((x, y), targets)
                    can_solve = targets in attainable[(*rows[0], x), (*rows[1], y)]
                    self.assertEqual(not missing, can_solve)
        self.assertGreater(calls, 3000)

    def test_fewest_workers_are_sufficient_across_every_small_boolean_table(self):
        # Include repeated programs, constant columns and incompatible labels.
        seen = 0
        for table in product(range(8), repeat=4):
            # The target vector is (False, True, True).
            points = list(
                zip(*[tuple(bool(c >> i & 1) for i in range(3)) for c in table], strict=True)
            )
            target = (False, True, True)
            system = fit(zip(points, target, strict=True))
            if isinstance(system, Conflict):
                continue
            seen += 1
            reduced, proved = system.compact()
            self.assertTrue(proved)
            expected = next(
                group
                for size in range(1, 5)
                for group in itertools.combinations(range(4), size)
                if target in closure([tuple(x[j] for j in group) for x in points])
            )
            self.assertEqual([reduced.predict(p) for p in points], [(x, x) for x in target])
            self.assertEqual(reduced.lower.support.bit_count(), len(expected))
            self.assertEqual(reduced.upper.support.bit_count(), len(expected))
            if len(expected) <= 2:
                self.assertEqual(reduced.lower.support, sum(1 << i for i in expected))
        self.assertGreater(seen, 1000)

    def test_worker_can_fail_every_example_and_still_be_sufficient(self):
        history = fit([([4, 2], 2), ([3, 1], 3)])
        self.assertEqual(history.contribution.requirements(), {0: "<=", 1: ">="})
        self.assertEqual(history.contribution.misses([1, 4], [2, 3]), [])
        self.assertEqual(history.contribution.misses([2, 2], [2, 3]), [1])
        self.assertIsInstance(fit([([4, 2, 1], 2), ([3, 1, 4], 3)]), Bounds)
        exact = fit([([0, 2], 1)])
        self.assertEqual(exact.contribution.requirements(), {0: "=="})
        with self.assertRaises(ValueError):
            exact.contribution.misses([], [])
