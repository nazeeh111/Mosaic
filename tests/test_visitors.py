"""Check the printer experiment without downloading or importing SymPy."""

import unittest

from bench.verify_visitors import load, verify
from bench.visitor_grid import parse, words
from bench.visitors import fragments, render


class VisitorTests(unittest.TestCase):
    def test_ordered_terms_and_invalid_prints(self):
        def read(s):
            return parse(words(s))

        self.assertEqual(read("-(A - B)⋅C + C×A"), {"AC": -1, "BC": 1, "CA": 1})
        self.assertEqual(read(r"3 \left(A+B\right) C - C B"), {"AC": 3, "BC": 3, "CB": -1})
        self.assertNotEqual(read("A*B - B*A"), read("B*A - A*B"))
        self.assertEqual(read("-2 A + A - B"), {"A": -1, "B": -1})
        for malformed in ("", "A)", "(A", "A/", "A*", "A +", "()", "A**B"):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                read(malformed)

    def test_can_change_separator_and_prefix_without_project_names(self):
        old = """class Formatter:
    def show_Block(self, value):
        return ','.join(map(self.show, value.children))
    def show_Row(self, value):
        return '/'.join(map(self.show, value.children))
"""
        left = """class Formatter:
    def show_Block(self, value):
        out = []
        for x in value.children:
            if isinstance(x, Row) and x.children[0] == 9:
                out.append('!' + self.show(Row(*x.children[1:])))
            else:
                out.append(self.show(x))
        return ','.join(out)
    def show_Row(self, value):
        return '/'.join(map(self.show, value.children))
"""
        right = """class Formatter:
    def show_Block(self, value):
        out = []
        for child in value.children:
            current = self.show(child)
            if current.startswith('!'):
                out.append(current)
            else:
                out.append(',' + current)
        return ''.join(out)
    def show_Row(self, value):
        return '/'.join(map(self.show, value.children))
"""
        base = {"printer.py": old}
        donors = {"a": {"printer.py": left}, "b": {"printer.py": right}}
        found = fragments(base, donors)
        self.assertEqual([(p.role, p.owner) for p in found], [("child", "a"), ("text", "b")])
        rendered = render(base, found)["printer.py"]
        self.assertIn("value.children[0] == 9", rendered)
        self.assertIn("return '!' + '/'.join(map(self.show, value.children[1:]))", rendered)
        self.assertIn("current.startswith('!')", rendered)
        self.assertEqual(fragments(base, {"a": donors["a"]}), [])
        self.assertEqual(
            fragments(base, {"a": {"printer.py": left.replace("[1:]", "[2:]")}, "b": donors["b"]}),
            [],
        )

    def test_signed_term_discrepancies_and_repeated_results(self):
        data = load()
        result = verify(data)
        fields = result["comparisons"]
        self.assertEqual(fields["grid"]["joint"]["differences"], 86)
        self.assertEqual(fields["grid"]["revised"]["differences"], 34)
        self.assertEqual(fields["grid"]["only-0"]["differences"], 10)
        self.assertEqual(fields["grid"]["only-2"]["differences"], 24)
        self.assertEqual(fields["wide"]["revised"]["differences"], 168)
        self.assertEqual(result["trials"]["calls"], 40)
        self.assertEqual(result["original"]["calls"], 22)
        self.assertEqual(result["selections"]["calls"], 8)
        data["grid-combined"]["values"]["0/-1/0/str"] = "A"
        with self.assertRaisesRegex(ValueError, "difference"):
            verify(data)

    def test_all_static_proposals_have_decisive_verdicts(self):
        from bench.visitor_bounds import RESULT
        from bench.visitor_bounds import verify as check_compositions

        records = load(RESULT)
        costs = check_compositions(records)
        self.assertEqual(costs["union"]["calls"], 290)
        self.assertEqual(costs["union"]["build_failures"], 246)
        self.assertEqual(costs["repeat"]["calls"], 7)
        self.assertEqual(sum(len(v["exceptions"]) for v in records["repeat"].values()), 13)
        self.assertAlmostEqual(costs["union"]["seconds"], 4343.902)
        key = next(iter(records["repeat"]))
        records["study"]["extra"][key]["failures"] = 0
        with self.assertRaisesRegex(ValueError, "unresolved test"):
            check_compositions(records)
