"""Static warnings must never be counted as test results."""

import unittest

from bench.static_screen import OUTPUT, fails, first_batch, missing, read_gz, summary


class StaticScreen(unittest.TestCase):
    def test_global_difference_excludes_builtins_and_enclosing_bindings(self):
        code = """from decimal import Decimal as D
def outer(x):
    def inner():
        return D(abs(x)) + absent
    return inner()
"""
        self.assertFalse(fails(code))
        self.assertEqual(missing(code), {"absent"})
        self.assertFalse(missing("absent = 1\n" + code))
        self.assertFalse(missing("from registry import *\n" + code))
        self.assertTrue(fails("if:"))

    def test_keep_missing_outcomes_and_available_warnings(self):
        data = read_gz(OUTPUT)
        groups = summary(data)
        self.assertEqual(groups["alignment"]["symbols"]["caught"], 21)
        self.assertEqual(groups["fresh"]["symbols"]["available"], 41)
        self.assertEqual(groups["fresh"]["compile"]["caught"], 8)
        self.assertEqual(groups["alignment"]["ruff"]["caught"], 23)
        first = first_batch(data, 1)
        self.assertEqual(first["fresh"]["ruff"]["public"], first["fresh"]["uniform"]["public"])
        self.assertAlmostEqual(first["alignment"]["ruff"]["unavailable"], 1 / 7)
        self.assertAlmostEqual(first["fresh"]["uniform"]["trials"], 4)
        key = next(iter(data["rows"]["14725"]["flags"]))
        del data["rows"]["14725"]["flags"][key]
        with self.assertRaises(ValueError):
            summary(data)
