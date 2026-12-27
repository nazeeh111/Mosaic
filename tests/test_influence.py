import unittest
from pathlib import Path

from mosaic.edits import Space
from mosaic.influence import proposals
from mosaic.unittest_probe import Coverage


class InfluenceTest(unittest.TestCase):
    def test_shift_prior_insertion_and_restore_later_regression(self):
        original = "def left():\n    return 0\n\n\ndef right():\n    return 1\n"
        repaired = original.replace("return 0", "a = 7\n    return a")
        donor = repaired.replace("return 1", "return 4")
        s = Space({"unit.py": original}, [{"unit.py": donor}])
        (b,) = s.originals
        rows = {0: 2, b: 1}
        traces = {0: {"unit.py": {2: 1}}, b: {"unit.py": {2: 1, 3: 1, 7: 2}}}
        mask, why = next(proposals(s, rows, traces))
        self.assertEqual(s.render(mask)["unit.py"], repaired)
        self.assertIn(why["checks"], (1, 2))

    def test_ambiguity_abstains_and_exclusive_hits_exchange(self):
        base = {"x.py": "x = 0\n", "y.py": "y = 0\n"}
        a = {"x.py": "x = 1\n", "y.py": "y = 5\n"}
        b = {"x.py": "x = 3\n", "y.py": "y = 1\n"}
        s = Space(base, [a, b])
        x, y = s.originals
        mixed = {m: {"x.py": {1: 3}, "y.py": {1: 3}} for m in (x, y)}
        self.assertFalse(list(proposals(s, {x: 1, y: 2}, mixed)))
        trace = {m: {"x.py": {1: 1}, "y.py": {1: 2}} for m in (x, y)}
        mask, why = next(proposals(s, {x: 1, y: 2}, trace))
        self.assertEqual(s.render(mask), {"x.py": "x = 1\n", "y.py": "y = 1\n"})
        self.assertEqual(mask, why["to"] ^ why["replace"])

    def test_profile_touches_only_supplied_paths(self):
        file = Path(__file__).resolve()
        p = Coverage(file.parent, [file.name])

        def local():
            return object()

        with p.test(2):
            local()
        self.assertEqual(set(p.data), {file.name})
        self.assertEqual(set(p.data[file.name].values()), {4})
