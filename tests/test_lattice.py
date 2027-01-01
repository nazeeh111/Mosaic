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
        self.assertEqual(conflict, Conflict(1, 2))
        self.assertEqual(fit_signs([(0b011, 0b001), (0, 0)], [0, 2, 1]), Conflict(0, 0))
        self.assertEqual(fit_signs([(3, 1), (1, 0)], [2]), Conflict(1, 0))
        bounds = fit([((0, 0, 1), 1), ((1, 1, 1), 1)])
        self.assertEqual(bounds.predict([1, 0, 1]), (1, 1))
        self.assertEqual(bounds.predict([1, 0, 0]), (0, 1))

    def test_no_formula_can_monotonically_reverse_the_only_distinction(self):
        self.assertEqual(fit([([4, 2], 2), ([3, 1], 3)]), Conflict(1, 0))
        self.assertEqual(fit([([0, 2, 4], 3)]), Conflict(0, 0))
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
