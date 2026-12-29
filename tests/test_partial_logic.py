"""Independent truth tables for the finite inference grammar."""

import itertools
import unittest

from bench.partial_logic import COMPLETE, PAIRS, emit, learn
from bench.relations import fit


def result(term, x, y):
    op, *children = term
    if not children:
        return {"a": x, "b": y, "True": True, "False": False}[op]
    values = [result(t, x, y) for t in children]
    if op == "not":
        return None if values[0] is None else not values[0]
    stop = op == "or"
    if stop in values:
        return stop
    return None if None in values else not stop


class LogicTests(unittest.TestCase):
    def test_all_sixteen_functions_on_nine_partial_observations(self):
        for targets in itertools.product((False, True), repeat=4):
            table = dict(zip(COMPLETE, targets, strict=True))
            solved = learn((p, (v,), i) for i, (p, v) in enumerate(table.items()))
            term = solved["expressions"][0]["term"]
            for x, y in PAIRS:
                allowed = {v for (a, b), v in table.items() if x in (None, a) and y in (None, b)}
                expected = next(iter(allowed)) if len(allowed) == 1 else None
                self.assertIs(result(term, x, y), expected)

    def test_ask_only_for_missing_input_and_flag_inconsistent_labels(self):
        examples = [(p, (p[0],), i) for i, p in enumerate(COMPLETE)]
        for i, p in enumerate(COMPLETE):
            partial = examples[:i] + examples[i + 1 :]
            self.assertEqual(learn(partial), {"status": "missing", "inputs": [list(p)]})
        self.assertEqual(
            learn(examples + [(COMPLETE[0], (True,), 4)]),
            {"status": "conflict", "examples": [0, 4]},
        )
        with self.assertRaises(ValueError):
            learn([((None, False), (False,), 1)])

    def test_learned_operations_and_counterexample_basis(self):
        answer = fit()
        self.assertEqual(len(set(answer["examples"])), 4)
        self.assertEqual([x["nodes"] for x in answer["expressions"]], [3, 4, 4])
        equal, less, more = (expr["term"] for expr in answer["expressions"])
        for a, b in COMPLETE:
            self.assertIs(result(equal, a, b), a and b)
            self.assertIs(result(less, a, b), a and not b)
            self.assertIs(result(more, a, b), b and not a)
        self.assertIsNone(result(less, True, None))
        self.assertIn("fuzzy_not", emit(less, "x", "y"))
