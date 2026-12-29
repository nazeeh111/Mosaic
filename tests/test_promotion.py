"""Exercise conversion recovery on an unrelated pair of in-memory representations."""

import unittest

from bench.promotion import discover

TYPES = """class Dense:
    def __init__(self, data):
        self.data = data

    def covers(self, other):
        return self.data >= other.data


class Sparse:
    def __init__(self, points):
        self.points = points

    def convert(self, target):
        fn = getattr(self, "_eval_convert_as_" + target.__name__, None)
        return (fn() if fn else None) or self

    def covers(self, other):
        hook = getattr(self, "_eval_covers", None)
        return hook(other) if hook else None


class Unused:
    def test(self, other):
        return None
"""
REGISTRY = """table = {}
def route(x, y):
    def decorate(fn):
        table[x, y] = fn
        def apply(a, b):
            return table[type(a), type(b)](a, b)
        return apply
    return decorate


@route(Dense, Dense)
def equivalent(left, right):
    return left.data == right.data


@route(Sparse, Sparse)
def equivalent(left, right):
    return left.points == right.points
"""
CONVERSION = """    def _eval_convert_as_Dense(self):
        if self.points is not None:
            return Dense(set(self.points))
"""
OVERRIDE = """    def _eval_covers(self, other):
        if isinstance(other, Dense):
            return False
"""
USE = "return self.convert(Dense).covers(other)"
BASE = {"types.py": TYPES, "registry.py": REGISTRY}


def programs():
    def insert(method):
        return {**BASE, "types.py": TYPES.replace("class Unused:", method + "\nclass Unused:")}

    return {
        "a": insert(CONVERSION),
        "b": {**BASE, "types.py": TYPES.replace("return None", USE)},
        "c": insert(OVERRIDE),
    }


class Representation(unittest.TestCase):
    def test_joint_proposal_reuses_compatible_consumer_and_guard(self):
        donors = programs()
        (rule,) = discover(BASE, donors)
        self.assertEqual((rule.provider, rule.use, rule.override), ("a", "b", "c"))
        versions = dict(rule.assemble(BASE, donors))
        for tag, program in versions.items():
            space = {}
            for path in BASE:
                exec(program[path], space)  # noqa: S102 - local fixture only
            one = space["Sparse"]([4])
            bad = space["Sparse"](None)
            right = space["Dense"]({4})
            if tag in ("joint", "override"):
                self.assertIs(one.covers(right), True)
                self.assertIsNone(bad.covers(right))
                self.assertIs(one.covers(space["Dense"]({3})), False)
            if tag in ("joint", "dispatch"):
                self.assertIs(space["equivalent"](one, right), True)
                self.assertIs(space["equivalent"](right, one), True)
                self.assertIsNone(space["equivalent"](right, bad))
                self.assertIsNone(space["equivalent"](bad, right))

    def test_three_distinct_roles_and_both_diagonals_required(self):
        for key in programs():
            pool = programs()
            del pool[key]
            self.assertEqual(list(discover(BASE, pool)), [])
        for match in ("@route(Sparse, Sparse)", "@route(Dense, Dense)"):
            other = {**BASE, "registry.py": REGISTRY.replace(match, "@route(Sparse, Dense)")}
            self.assertEqual(list(discover(other, programs())), [])
        for replacement in (
            "return self.convert(Sparse).covers(other)",
            "return self.convert(Dense).miss(other)",
        ):
            pool = programs()
            pool["b"]["types.py"] = pool["b"]["types.py"].replace(USE, replacement)
            self.assertEqual(list(discover(BASE, pool)), [])

    def test_single_provider_uses_no_other_program(self):
        donors = programs()
        (joint,) = discover(BASE, donors)
        one = {"a": donors["a"]}
        (alone,) = discover(BASE, one, single=True)
        result = dict(alone.assemble(BASE, one))
        self.assertEqual(set(result), {"dispatch", "provider"})
        self.assertEqual(result["dispatch"], dict(joint.assemble(BASE, donors))["dispatch"])
