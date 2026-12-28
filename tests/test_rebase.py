"""Characterize when relative changes can recover something outside ordinary unions."""

import unittest

from bench.rebase import apply, delta, proposals
from mosaic.edits import Space
from mosaic.workspace import digest


class RelativeTests(unittest.TestCase):
    def test_change_two_fields_inside_a_shared_insertion(self):
        base = {"x.py": "def f():\n    pass\n"}

        def tree(a, b):
            return {"x.py": f"def f():\n    return {a}, {b}\n    pass\n"}

        programs = [base, tree(0, 0), tree(1, 0), tree(0, 2)]
        trees = {digest(t): t for t in programs}
        results = dict(zip(trees, [0, 0, 1, 2], strict=True))
        space = Space(base, programs[1:])
        masks, full = space.universe()
        self.assertTrue(full)
        self.assertNotIn(tree(1, 2), [space.render(m) for m in masks])
        self.assertEqual(list(proposals(trees, results, digest(base), alternate=False)), [])
        answer, why = next(proposals(trees, results, digest(base)))
        self.assertEqual(answer, tree(1, 2))
        self.assertEqual(why["ancestor"], digest(tree(0, 0)))
        self.assertEqual(set(why["ends"]), {digest(tree(1, 0)), digest(tree(0, 2))})
        self.assertEqual(list(proposals(trees, dict.fromkeys(trees, None), digest(base))), [])

    def test_reproduction_coordinates(self):
        old = {"p": "one two\nthree\n", "q": None, "r": "delete"}
        new = {"p": "alpha two beta\n3\n", "q": "new", "r": None}
        for before, after in ((old, new), (new, old)):
            self.assertEqual(apply(before, delta(before, after)), after)
