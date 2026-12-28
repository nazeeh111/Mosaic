"""Generate the boundary of a guard from distinct failed edits at one site."""

import unittest

from mosaic.edits import Space, bits
from mosaic.engine import solve
from mosaic.propagation import proposals

BASE = """def encode(tag, value):
    out = {}
    out['units'] = 0
    if value:
        out['units'] = len(value)
    return out
"""


def inputs():
    # An early return from a method mutating a provided dictionary.
    base = BASE.replace("tag, value", "out, tag, value").replace("    out = {}\n", "")
    first = base.replace(
        "    out['units'] = 0", "    if tag == 'X':\n        return\n    out['units'] = 0"
    )
    second = base.replace(
        "    out['units'] = 0\n    if value:", "    if tag.upper() not in ('X', 'Y') and value:"
    )
    return [{"f.py": text} for text in (base, first, second)]


def check(tree):
    env = {}
    exec(tree["f.py"], env)  # noqa: S102 - locally authored fixture and its derived edits

    def apply(tag, value):
        out = {}
        env["encode"](out, tag, value)
        return out.get("units")

    values = (apply("X", ""), apply("Y", ""), apply("Z", ""), apply("X", "foo"))
    return sum(1 << i for i, (v, w) in enumerate(zip(values, [None, None, 0, 3])) if v == w)


class GuardScope(unittest.TestCase):
    def test_two_recipes_cover_more_inputs_than_a_wide_guard(self):
        base, a, b = inputs()
        self.assertEqual([check(t) for t in (base, a, b)], [12, 5, 3])
        space = Space(base, [a, b], propagate=True)
        result = solve(space, list("abcd"), lambda t, _: {"passed": check(t)}, budget=1)
        self.assertEqual(result["status"], "recovered")
        bit = result["winner"]
        self.assertEqual(space.propagated[bit]["action"], "default")
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "scope")
        self.assertEqual(set(bits(space.inputs(bit))), set(space.originals))
        self.assertEqual(check(space.render(bit)), 15)
        for mask in space.originals:
            self.assertFalse(space.valid(mask | bit))
        self.assertEqual(space.inputs(bit), sum(space.originals))
        self.assertFalse(Space(base, [a, b], propagate=True, scoped=False).propagated)
        for pool in ([a], [b], [b, b]):
            self.assertFalse(Space(base, pool, propagate=True).propagated)
        self.assertFalse(Space(base, [a, b]).propagated)

    def test_unknown_is_neither_a_gain_nor_proof_of_a_loss(self):
        base, a, b = inputs()
        space = Space(base, [a, b], propagate=True)
        left, right = space.originals
        for hidden in (0, 2, 4):
            rows = {0: 12, left: 5 | hidden, right: 3}
            unknown = {left: hidden} if hidden else {}
            if hidden == 4:
                rows[left] = 5
            self.assertEqual(len(list(proposals(space, rows, unknown, 15))), int(hidden == 0))
        self.assertFalse(list(proposals(space, {0: 12, left: 7, right: 3}, {}, 15)))

    def test_two_disjoint_early_returns_can_share_one_location(self):
        base = {"f.py": "def save(log, tag):\n    log.append(tag)\n"}
        pool = [
            {
                "f.py": base["f.py"].replace(
                    "    log.", f"    if tag == {key!r}:\n        return\n    log."
                )
            }
            for key in ("wait", "abort")
        ]
        space = Space(base, pool, propagate=True)
        (b,) = space.propagated
        self.assertEqual(space.propagated[b]["action"], "return")
        env = {}
        exec(space.render(b)["f.py"], env)  # noqa: S102 - locally derived fixture
        log = []
        for v in ("abort", "wait", "go"):
            env["save"](log, v)
        self.assertEqual(log, ["go"])

    def test_exclude_unsupported_selectors_actions_and_sites(self):
        base, a, b = inputs()
        for text in [
            b["f.py"].replace("tag.upper()", "value"),
            b["f.py"].replace("tag.upper()", "tag.choose()"),
            b["f.py"].replace("('X', 'Y')", "('P', 'Q')"),
            b["f.py"].replace("('X', 'Y')", "('X', input())"),
            b["f.py"].replace("('X', 'Y')", "('X',)"),
            b["f.py"].replace("not in", "in"),
            b["f.py"].replace("def encode", "def other"),
        ]:
            self.assertFalse(Space(base, [a, {"f.py": text}], propagate=True).propagated, text)
        for expr in ("return False", "raise Exception()", "tag = None"):
            changed = {"f.py": a["f.py"].replace("return\n", expr + "\n")}
            self.assertFalse(Space(base, [changed, b], propagate=True).propagated)
