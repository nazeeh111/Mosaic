"""Integer equivalence gets its authority from contradictions, never from a sample."""

from __future__ import annotations

import itertools
import unittest
from copy import deepcopy

from mosaic import linear
from mosaic.lattice import Formula


def execute(params, lines, point):
    namespace = {}
    code = "def f(" + ", ".join(params) + "):\n" + "".join("    " + line + "\n" for line in lines)
    exec(compile(code, "<checked-test>", "exec"), namespace)  # noqa: S102 - local fixtures only
    return namespace["f"](*point)


class IntegerRewrites(unittest.TestCase):
    def test_specialized_checker_is_independent_of_synthesis(self):
        from bench.verify_lattice_native import SHORT, check_proof, read, verify

        self.assertEqual(verify()["proofs"], 352)
        proof = read(SHORT)["trials"][0]["equivalence"]
        witness = proof["coordinates"][1]["weights"][-1]
        witness[:] = [0] * len(witness)
        with self.assertRaisesRegex(ValueError, "unproved"):
            check_proof(proof)
        proof["coordinates"][1]["weights"].pop()
        with self.assertRaisesRegex(ValueError, "omitted"):
            check_proof(proof)

    def test_exact_integer_elimination(self):
        system = [(2, 1, -3), (1, -1, -4), (-1, 0, 2)]
        proof = linear.refute(system)
        self.assertTrue(linear.validate(system, proof))
        self.assertFalse(linear.validate(system, [-1, 0, 0]))
        self.assertFalse(linear.validate(system, proof[:-1]))
        self.assertFalse(linear.validate(system, [True] * 3))
        self.assertFalse(linear.validate([*system[:2], (-1, 0, 4)], proof))
        with self.assertRaises(linear.Unsupported):
            linear.refute([*system[:2], (-1, 0, 4)])

    def test_catches_a_step_outside_the_counterexample_sieve(self):
        bodies = ["return x", "if x > 20000:\n    return x+1\nreturn x"]
        for domain in ("integers", "nonnegative"):
            self.assertIsNone(linear.shorten(("x",), bodies, Formula(True, (1, 2)), None, domain))

    def test_only_comparable_integer_programs(self):
        bad = [
            "return x > 0",
            "return 0.5",
            "if x < 0:\n    return 42",
            "return x / 4",
            "return x * x",
            "return f(x)",
            "return y",
            "return True",
            "while x:\n    x -= 1\nreturn x",
            "if x == 0:\n    return 1\nreturn 2",
            "x, y = y, x\nreturn y",
        ]
        for body in bad:
            with self.subTest(body=body):
                self.assertIsNone(
                    linear.shorten(
                        ("x",), ["return x", body], Formula(True, (1, 2)), None, "integers"
                    )
                )

    def test_unguarded_claim_would_be_false(self):
        params = ["n", "k"]
        bodies = [
            "if n < 0:\n    return n - 1\nreturn n + k",
            "if k > n:\n    return k + n\nreturn n - k",
        ]
        formula = Formula(True, (1, 2))
        lines, proof = linear.shorten(params, bodies, formula, None, "nonnegative")
        self.assertGreater(proof["systems"], 0)
        self.assertIsNone(linear.shorten(params, bodies, formula, None, "integers"))
        self.assertEqual(execute(params, lines, [-1, -3]), -4)
        self.assertEqual(max(execute(params, b.splitlines(), [-1, -3]) for b in bodies), 2)
        forged = deepcopy(proof["coordinates"])
        forged[0]["leaves"][0][0] += 1
        with self.assertRaises(linear.Unsupported):
            linear.check_rendered(lines, params, None, forged)

    def test_dual_formulas_vector_results_and_the_reversed_boundaries(self):
        params = ("n", "m")
        for kind, shape in [("tuple", "({}, {})"), ("list", "[{}, {}]")]:

            def pair(a, b, shape=shape):
                return "return " + shape.format(a, b)

            bodies = [
                pair("n", "-n"),
                pair("m", "-m"),
                "d = m\nd -= n\nif d >= 0:\n    " + pair("n", "-n") + "\n" + pair("m", "-m"),
            ]
            for form in (Formula(True, (3, 5, 6)), Formula(False, (3, 5, 6))):
                output, proof = linear.shorten(params, bodies, form, kind, "integers")
                self.assertEqual(len(proof["coordinates"]), 2)
                for point in itertools.product((-(10**60), -5, -1, 0, 1, 2, 9, 10**90), repeat=2):
                    rows = [execute(params, b.splitlines(), point) for b in bodies]
                    result = execute(params, output, point)
                    self.assertEqual(type(result).__name__, kind)
                    self.assertEqual(list(result), [form(v) for v in zip(*rows, strict=True)])
                with self.assertRaises(linear.Unsupported):
                    linear.check_rendered(
                        [output[0], "return 42"], params, kind, proof["coordinates"]
                    )

    def test_order_of_nonconsecutive_implementations_is_preserved(self):
        formula = Formula(True, (2, 8))
        lines, proof = linear.shorten(
            ("x",), ["", "return x+3", "", "return -x-5"], formula, None, "integers"
        )
        self.assertEqual(proof["systems"], 6)
        for v in range(-15, 10):
            self.assertEqual(execute(("x",), lines, (v,)), max(v + 3, -v - 5))
