"""A worker can supply a useful question without supplying a test oracle."""

import ast
import unittest
from copy import deepcopy

from bench.input_screen import literal, review
from bench.verify_observations import OUTPUT, check, read_gz


class WorkerQuestions(unittest.TestCase):
    def test_whole_command_and_bound_inputs_required(self):
        body = "from sympy import Min as m; print(m(2, 3))"
        self.assertEqual(len(review(ast.parse(body), "sympy")), 1)
        for rest in (
            "; print(m(x))",
            "; m=2",
            "; print(m(*[2]))",
            "; print(m(2,arg=3,arg=5))",
            "; print(m.__name__)",
            "; print(m(2),end='')",
            "; import os",
            "; from sympy import *",
            "; alias=m; print(alias())",
            "; k = j = 1",
        ):
            with self.subTest(rest=rest), self.assertRaises(ValueError):
                review(ast.parse(body + rest), "sympy")
        for text in ('python -c "$unresolved"', "python -c 'x' && echo ok", "python -c 'x' 2>&1"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                literal(text)
        self.assertEqual(literal("python -c '" + body + "'"), body)

    def test_names_are_resolved_from_assignments(self):
        def identify(code):
            return review(ast.parse(code), "sympy")[0]["id"]

        before = identify("from sympy import Min; x = Min(2); print(x)")
        self.assertEqual(before, identify("from sympy import Min as t; print(t(2))"))
        self.assertNotEqual(before, identify("from sympy import Max; x = Max(2); print(x)"))

    def test_count_all_pairs_and_withhold_unstable_questions(self):
        data = read_gz(OUTPUT)
        counts, missing, charges = check(data)
        self.assertFalse(missing)
        self.assertEqual(charges["executions"], 38)
        self.assertEqual((counts["same"], counts["unequal"]), (51, 14))
        self.assertEqual(counts["printed-unequal"], 1)
        self.assertEqual(counts["printed-unique-unequal"], 0)
        self.assertEqual(counts["issue-unique-unequal"], 2)
        changed = deepcopy(data)
        key = changed["reverse"]["identity"]["programs"][1]
        changed["reverse"][key]["values"]["issue"][0] = {"exception": "different"}
        counts, missing, _ = check(changed)
        self.assertEqual(missing, {key: "question order"})
        self.assertGreater(counts["missing-same"] + counts["missing-unequal"], 0)
        del changed["reverse"][key]
        with self.assertRaises(ValueError):
            check(changed)
