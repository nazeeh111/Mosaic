import unittest

from bench.analogy import proposals


def attempts(before, after, hits=None):
    candidates = proposals(
        {"p.py": before},
        {"p.py": after},
        profile=None if hits is None else {"p.py": hits},
        passed=5,
        gain=1,
        uncovered=2,
    )
    return [(tree["p.py"], explanation) for tree, explanation in candidates]


class AnalogyTests(unittest.TestCase):
    def test_copy_complete_expression_between_methods_without_rewriting_other_bytes(self):
        before = "class A:\r\n    def a(self): pass\r\n    def b(self): pass\r\n"
        after = (
            "class A:\r\n    def a(self): self.café = option.format  # keep\r\n"
            "    def b(self): self.café = False  # local\r\n"
        )
        self.assertEqual(len(attempts(before, after)), 2)
        good = attempts(before, after, {"2": 1, "3": 2})
        self.assertEqual(len(good), 1)
        edited, why = good[0]
        self.assertEqual(edited, after.replace("False", "option.format"))
        self.assertEqual(
            why, {"source": 2, "destination": 3, "support": 1, "missing": 2, "path": "p.py"}
        )
        for hits in ({"2": 3, "3": 2}, {"2": 1, "3": 3}, {"2": 4, "3": 2}, {}, {"2": 1, "3": 6}):
            self.assertFalse(attempts(before, after, hits))

    def test_different_owners_unedited_sites_and_calls_do_not_supply_patterns(self):
        self.assertFalse(
            attempts("class A: pass\nclass B: pass", "class A: x = first\nclass B: x = second")
        )
        self.assertFalse(attempts("x = first\n", "x = first\nx = second\n"))
        for source in (
            "factory()",
            "'literal'",
            "arg.attr()",
            "x + 2",
            "[left]",
            "obj[0]",
            "1",
            "(",
        ):
            self.assertFalse(attempts("pass\n", f"m.x = {source}\nm.x = None\n"))
        self.assertFalse(attempts("pass\n", "a.x = first\nb.x = second\n"))
        self.assertFalse(attempts("pass\n", "m.x = first\nm.x = first\n"))
