"""One position can have several distinct numerical meanings."""

import unittest

from mosaic.offsets import changes, proposals, queue


def versions(before, after):
    return list(proposals({"f.py": before}, {"f.py": after}))


class Offsets(unittest.TestCase):
    def test_condition_can_be_fixed_inside_a_call(self):
        base = "def f(n, k):\n    return False\n"
        edited = "def f(n, k):\n    if n < pow(2, k):\n        return True\n    return False\n"
        trials = versions(base, edited)
        self.assertEqual(trials[0][1]["f.py"], edited.replace("<", "<="))
        self.assertIn(
            edited.replace("pow(2, k)", "pow(2, (k + 1))"),
            [t["f.py"] for change, t in trials if change.role == "argument"],
        )

    def test_unicode_and_original_spacing_under_two_orders(self):
        base = "def f(é, n):\r\n    return é[0] if n > 2 else None\r\n"
        source = base.replace("é[0]", "é[n]")
        ordered = versions(base, source)
        change, result = ordered[0]
        self.assertEqual(change.role, "index")
        self.assertFalse(change.inherited)
        self.assertEqual(result["f.py"], source.replace("[n]", "[(n + 1)]"))
        lexical = list(proposals({"f.py": base}, {"f.py": source}, lexical=True))
        self.assertCountEqual(ordered, lexical)
        self.assertIn(source.replace(">", ">="), [t["f.py"] for c, t in ordered if c.inherited])

    def test_exact_regrouping_and_no_loop_step_changes(self):
        body = "def g(n, x):\n    return x[n : n << 2 : 3]\n"
        versions_ = versions(None, body)
        upper = [t["f.py"] for c, t in versions_ if c.role == "stop" and c.shift > 0]
        self.assertEqual(upper, [body.replace("n << 2", "((n << 2) + 1)")])
        loop = "for x in range(1, n, 2):\n    pass\n"
        self.assertEqual(
            [(c.role, c.shift) for c, _ in versions(None, loop)],
            [("stop", 1), ("stop", -1), ("start", 1), ("start", -1)],
        )

    def test_no_execution_on_preview_and_skip_invalid_inputs(self):
        side_effect = "raise AssertionError('should not run')\n"
        for text in (side_effect, "if :\n", "", None, "return True\n"):
            self.assertFalse(versions(None, text))
        self.assertFalse(list(changes("sample.txt", "", "x = a[0]")))
        self.assertFalse(versions("t = x[1]", "t = x[1]"))
        self.assertTrue(versions(None, side_effect + "n = seq[0]\n"))

    def test_alternates_and_continues_after_a_short_stream(self):
        base = {"m.py": "pass", "keep.py": "z = seq[0]"}
        sources = [
            (k, {**base, "m.py": "def f(n):\n    return " + expr + "\n"})
            for k, expr in enumerate(("n", "x[n]", "n - 2"))
        ]
        steps = list(queue(base, sources))
        self.assertEqual([k for k, _, t in steps], [0, 1, 0, 1, 1, 1])
        self.assertTrue(all(t["keep.py"] == base["keep.py"] for k, e, t in steps))
