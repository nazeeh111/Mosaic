"""Executable examples for extrapolation through a Python interface."""

import json
import unittest

from mosaic.edits import Space, bits
from mosaic.engine import solve
from mosaic.propagation import proposals

LIB = "pkg/parser.py"
FACADE = "pkg/view.py"
WRAPPER = """from pkg.parser import parse as convert

def render(δ, separator: str):
    "Preserve the public entry point."
    return convert(δ, separator)
"""
TARGET = """def parse(data, sep):
    return data.split(sep)
"""


def forwarding(wrapper=WRAPPER, default="None"):
    base = {LIB: TARGET, FACADE: wrapper}

    def donor(body):
        return {
            **base,
            LIB: TARGET.replace("sep):", f"sep={default}):").replace(
                "return data.split(sep)", body
            ),
        }

    pool = [
        donor("return data.split(sep or '|')"),
        donor("return data.split('|' if sep is None else sep)"),
    ]
    return base, pool


def guard(error="raise LookupError()", other="not values", action="return default"):
    return {
        "x.py": f"""def choose(values, default):
    if not values:
        {error}
    values = [v for v in values if v is not None]
    if {other}:
        {action}
    return values[0]
"""
    }


class PropagationTests(unittest.TestCase):
    def test_alias_with_other_argument_names_and_literal_sentinel(self):
        base, pool = forwarding()
        s = Space(base, pool, propagate=True)
        (b,) = s.propagated
        site = s.propagated[b]
        self.assertEqual(site["kind"], "forward")
        self.assertFalse(s.valid(b))
        self.assertEqual(s.close(b), b | site["provider"])
        self.assertTrue(s.valid(s.close(b)))
        rows = {0: 0, **dict.fromkeys(s.originals, 1)}
        candidates = list(proposals(s, rows, {}, 3))
        self.assertEqual(candidates[0][0], s.originals[1] | b)
        self.assertEqual(s.inputs(candidates[0][0]), s.originals[1])
        tree = s.render(candidates[0][0])
        self.assertEqual(tree[FACADE], WRAPPER.replace("str):", "str=None):"))
        self.assertEqual(tree[LIB], pool[1][LIB])
        self.assertFalse(list(proposals(s, rows, {s.originals[1]: 2}, 3)))
        self.assertFalse(list(proposals(s, rows, {}, 1)))
        self.assertFalse(Space(base, pool).propagated)
        self.assertFalse(Space(base, pool[:1] * 3, propagate=True).propagated)

    def test_no_overreach_through_a_similar_wrapper(self):
        for before, after in [
            ("pkg.parser", "another.parser"),
            ("convert(δ, separator)", "convert(separator, δ)"),
            ("convert(δ, separator)", "convert(δ, separator.lower())"),
            ("separator: str", "separator: str = '|'"),
            ("return convert", "print(1)\n    return convert"),
            ("as convert", "as convert\nconvert = other"),
            ("as convert", "as convert\nfrom elsewhere import other as convert"),
        ]:
            base, pool = forwarding(WRAPPER.replace(before, after))
            self.assertFalse(Space(base, pool, propagate=True).propagated, (before, after))
        for default in ("object()", "'abc'", "0"):
            self.assertFalse(Space(*forwarding(default=default), propagate=True).propagated)

    def test_same_guard_reuses_the_base_return_even_with_flat_checks(self):
        s = Space(guard(), [guard("return False"), guard("return 1")], propagate=True)
        seen = []

        def check(tree, role):
            scope = {}
            exec(tree["x.py"], scope)  # noqa: S102 - fixture functions only

            def ok(values):
                try:
                    return scope["choose"](values, 9) == 9
                except LookupError:
                    return False

            seen.append(role)
            return {"passed": int(ok([])) + 2 * int(ok([None]))}

        plan = solve(s, ["missing", "filtered"], check, budget=1)
        self.assertEqual(seen, ["base", "input", "input", "search"])
        self.assertEqual(plan["status"], "recovered")
        self.assertEqual(plan["trace"][-1]["decision"]["arm"], "guard")
        self.assertEqual(s.render(plan["winner"]), guard("return default"))
        self.assertEqual(s.inputs(plan["winner"]), 0)
        self.assertEqual(len(s.propagated), 1)
        json.dumps(s.propagated)
        self.assertFalse(list(bits(s.inputs(plan["winner"]))))

    def test_extended_contract_can_use_measured_improvement_only(self):
        s = Space(*forwarding(), propagate=True)
        a, b = s.originals
        partial = {a: 4, b: 4}
        rows = {0: 0, a: 5, b: 5}
        self.assertFalse(list(proposals(s, rows, partial, 7, partial=False)))
        result = list(proposals(s, rows, partial, 7))
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0][1]["missing"], 2)
        self.assertFalse(list(proposals(s, {0: 0, a: 4, b: 4}, partial, 7)))
        self.assertFalse(list(proposals(s, {0: 0, a: 5, b: 5}, partial, 5)))

    def test_guard_restrictions(self):
        for options in (
            {"action": "return call()"},
            {"other": "values is None"},
            {"action": "return undefined"},
            {"action": "return 'secret'"},
        ):
            base = guard(**options)
            pool = [guard("return False", **options), guard("return 1", **options)]
            self.assertFalse(Space(base, pool, propagate=True).propagated)
        s = Space(guard(), [guard("return False")] * 2, propagate=True)
        self.assertFalse(s.propagated)

    def test_no_repaired_behavior_from_already_supplied_edit(self):
        base, pool = forwarding()
        pool.append({**base, FACADE: WRAPPER.replace("str):", "str=None):")})
        self.assertFalse(Space(base, pool, propagate=True).propagated)
