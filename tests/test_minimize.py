import unittest

from mosaic.edits import Space
from mosaic.engine import solve


class ReductionTests(unittest.TestCase):
    def test_remove_redundant_subedit_within_budget(self):
        space = Space({"f": "a b c"}, [{"f": "A B c"}, {"f": "a b C"}])

        def measure(tree, role):
            return {"passed": int("A" in tree["f"]) + 2 * int("C" in tree["f"])}

        r = solve(space, ["a", "c"], measure, budget=4, method="whole", reduce=True)
        self.assertEqual(r["first_hit"], 1)
        self.assertEqual(space.render(r["winner"]), {"f": "A b C"})
        self.assertTrue(r["single_deletion_minimal"])
        self.assertLessEqual(r["attempts"], 4)
        r = solve(space, ["a", "c"], measure, budget=1, method="whole", reduce=True)
        self.assertFalse(r["single_deletion_minimal"])
        self.assertEqual(r["attempts"], 1)

    def test_broken_deletion_is_not_minimality_proof(self):
        space = Space({"f": "a b c"}, [{"f": "A B c"}, {"f": "a b C"}])

        def measure(tree, role):
            return {
                "passed": None
                if role == "reduce"
                else int("A" in tree["f"]) + 2 * int("C" in tree["f"])
            }

        r = solve(space, ["a", "c"], measure, budget=4, method="whole", reduce=True)
        self.assertFalse(r["single_deletion_minimal"])
        self.assertTrue(r["invalid_observations"])
