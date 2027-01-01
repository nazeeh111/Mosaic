"""Compare trace-based elimination and intervention claims with direct choice enumeration."""

import itertools
import unittest

from mosaic.call_facts import catalog, expression, facts
from mosaic.call_plan import Trace, blocks, choose, partitions, unpack
from mosaic.switches import conditions, decide, guard


def record(calls, passed, provider):
    merged = [facts(args) for test in calls for args in test]
    data = {
        "visits": [[j, len(test)] for j, test in enumerate(calls)],
        "columns": catalog(merged),
    }
    return unpack(["x"], len(calls), data, passed, {"when": [], "yes": provider, "no": provider})


class Decisions(unittest.TestCase):
    def test_exhaustive_trace_cuts(self):
        for old, new in itertools.product(range(16), repeat=2):
            for visits in ([[0, 4]], [[1, 1], [0, 3]], [[0, 1], [1, 2], [2, 1]]):
                for ok in range(1 << len(visits)):
                    old_trace = Trace(visits, {}, ok, 0, 1, old)
                    rectangles = list(blocks(old_trace, new))
                    for a, b in itertools.permutations(range(3), 2):
                        banned = any((i in (None, a) and j in (None, b)) for i, j in rectangles)
                        actual = False
                        offset = 0
                        for k, n in visits:
                            actual |= not (ok >> k) & 1 and all(
                                (0 if old >> h & 1 else 1) == (a if new >> h & 1 else b)
                                for h in range(offset, offset + n)
                            )
                            offset += n
                        self.assertEqual(banned, actual)

    def test_agreement_can_block_a_pair_that_would_route_every_call_differently(self):
        # No results are equal between providers 0 and 1. Provider 2
        # matches 0 only on the first call and 1 only on the second.
        prior = Trace([[0, 2]], {}, 0, 0, 1, 1, (1, 2, 3))
        self.assertEqual(set(blocks(prior, 1)), {(0, 1), (0, 2), (2, 1), (2, 2)})
        self.assertEqual(set(blocks(prior, 2)), {(1, 0), (2, 0), (1, 2), (2, 2)})
        self.assertEqual(set(blocks(prior, 0)), {(None, 2)})
        for old, new, equal in itertools.product(range(8), repeat=3):
            trace = Trace([[0, 3]], {}, 0, 0, 1, old, (0, 0, equal))
            blocked = set(blocks(trace, new))
            for a, b in itertools.permutations(range(3), 2):
                match = True
                for i in range(3):
                    provider = a if new >> i & 1 else b
                    original = 0 if old >> i & 1 else 1
                    if provider != original and not (provider == 2 and equal >> i & 1):
                        match = False
                banned = any(i in (None, a) and j in (None, b) for i, j in blocked)
                self.assertEqual(match, banned)

    def test_one_call_is_the_intersection_solver(self):
        args = [[[-5]], [[0]], [[1]], [[4]]]
        for a, b, c in itertools.product(range(15), repeat=3):
            passed = dict(enumerate([a, b, c]))
            records = [record(args, score, i) for i, score in passed.items()]
            quality = {i: (4 - v.bit_count(), 0, 3, str(i)) for i, v in passed.items()}
            plan = choose(["x"], list("abcd"), records, quality)
            columns, _ = partitions(records)
            fast = decide(list(records[0].columns.items()), 4, passed, quality, mode="single")
            if fast is None:
                self.assertIsNone(plan["proposal"])
            else:
                order, i, j = fast
                best = plan["proposal"]
                self.assertEqual(
                    (best["condition"], best["yes"], best["no"]),
                    (guard(columns, order, ["x"]), i, j),
                )
            regions = {15}
            for _, m in conditions(columns, (1 << 12) - 1, mode="single"):
                regions.update([m & 15, 15 ^ (m & 15)])
            least = min(
                (m.bit_count(), m.bit_count())
                for m in regions
                for v in passed.values()
                if v | m == 15
            )
            job = plan["specialist"]
            self.assertEqual((len(job["affected"]), job["calls_on_fallback"]), least)

    def test_minimum_affected_tests_includes_shared_calls_and_ignores_unvisited_tests(self):
        records = [record([[[-4]], [[0], [1]], [[2]], [], [[0], [1]]], 0b01101, 0)]
        plan = choose(["x"], list("abcde"), records, {0: (2, 0, 4, "0")})
        job = plan["specialist"]
        self.assertEqual(job["fix"], ["b", "e"])
        self.assertEqual(job["affected"], ["b", "e"])
        self.assertEqual(job["calls_on_fallback"], 2)
        self.assertEqual(job["preserve"], ["a", "c", "d"])
        with self.assertRaisesRegex(ValueError, "did not reach"):
            record([[[-1]], []], 0, 0)

    def test_no_overloaded_operations_or_secrets_in_features(self):
        class Hostile:
            def __eq__(self, x):
                raise AssertionError

            __bool__ = __lt__ = __len__ = __hash__ = __eq__

        d = facts([Hostile(), [Hostile()], {"x": Hostile()}, "a private string"])
        self.assertEqual({k for k in d if k[1] == 0}, {("none", 0)})
        self.assertNotIn("private", repr(d))
        self.assertNotIn(("repeated", 1), d)

    def test_emitted_operations_on_builtin_values_match_instrumentation(self):
        for args in (
            [0, -2, 1, 3.2, None, True],
            ["", "aba", "ABC", b"xx", b" 3 "],
            [[1, 2], [None], [None, "x"], [], (1, 2), {"x": 3}],
            [[4, 3], 1, 0, "x", 3.5, []],
        ):
            params = ["v" + str(i) for i in range(len(args))]
            observed = facts(args)
            env = dict(zip(params, args, strict=True))
            for key, value in observed.items():
                code = expression(key, params)
                self.assertIs(bool(eval(code, env)), value, code)  # Closed local grammar.
            cols = catalog([observed])
            self.assertEqual({key: bool(m) for key, m in cols}, observed)
