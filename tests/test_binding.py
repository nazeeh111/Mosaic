"""Test diagnostic-guided Boolean adaptation on an unrelated in-memory example."""

import unittest

from bench.binding import candidates, receipt
from bench.evidence import sha
from bench.observe_binding import rejected

ORIGINAL = """class Plan:
    def collect(self):
        return [1, 2]


def plan(size=2):
    return Plan


def pipeline(size=2):
    values = {'size': size}
    return plan(**values)
"""
PATCH = """class Plan:
    live = True

    def collect(self):
        if not self.live:
            return []
        return [1, 2]


def plan(size=2, live=True):
    Out = Plan
    Out.live = live
    return Out


def pipeline(size=2):
    values = {'size': size}
    return plan(**values)
"""


class BindingTests(unittest.TestCase):
    def test_mismatch_from_an_execution(self):
        scope = {}
        exec(ORIGINAL, scope)  # noqa: S102 - self-contained local fixture
        events = []
        for name in ("plan", "pipeline"):
            try:
                scope[name](dry=True)
            except TypeError as exc:
                events.append(rejected(str(exc)))
        self.assertEqual(events, [("plan", "dry"), ("pipeline", "dry")])
        base = {"p.py": ORIGINAL}
        new = {"p.py": PATCH}
        (selected,) = candidates(base, {sha(new): new}, events)
        self.assertEqual(selected.rank, (False, False, False))
        self.assertEqual(len(receipt(selected)["variants"]), 4)
        for label, tree in selected.variants.items():
            env = {}
            exec(tree["p.py"], env)  # noqa: S102 - self-contained local fixture
            for name in ("plan", "pipeline"):
                f = env[name]
                self.assertEqual(f()().collect(), [1, 2])
                if label.startswith("direct") and name == "pipeline":
                    with self.assertRaises(TypeError):
                        f(dry=True)
                else:
                    self.assertEqual(
                        f(dry=True)().collect(), [] if label.endswith("reverse") else [1, 2]
                    )

    def test_no_unguarded_diagnostic_text_or_unrelated_caller(self):
        for string in (
            "",
            "bad() got an unexpected keyword argument 'def'",
            "run() got an unexpected keyword argument 'x.y'",
            "<lambda>() got an unexpected keyword argument 'ok'",
        ):
            self.assertIsNone(rejected(string))
        new = {"p.py": PATCH}
        for events in (
            [],
            [("plan", "dry")],
            [("plan", "dry"), ("pipeline", "fake")],
            [("plan", "()"), ("pipeline", "()")],
        ):
            self.assertEqual(candidates({"p.py": ORIGINAL}, {sha(new): new}, events), [])
