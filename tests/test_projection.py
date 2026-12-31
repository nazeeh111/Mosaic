"""Product checks for smaller edits suggested by failed Python programs."""

import unittest

from mosaic.edits import Space, bits
from mosaic.engine import solve


def table(*texts):
    return [{"p.py": x} for x in texts]


def score(space, values, n=3):
    return solve(
        space, list("abcd")[:n], lambda tree, role: {"passed": values[tree["p.py"]]}, budget=1
    )


class ProjectionTests(unittest.TestCase):
    def test_contradictory_results_prompt_one_new_keyword_site(self):
        plain = """def create(obj, records, warn):
    obj.rows = build()
    if warn:
        obj.rows = build(records)
    return obj.rows
"""
        a = plain.replace("build()", "build(mode='quiet')")
        b = a.replace("if warn:", "if not warn:")
        expected = a.replace("build(records)", "build(records, mode='quiet')")
        base, *programs = table(plain, a, b)
        s = Space(base, programs, propagate=True)
        (bit,) = s.propagated
        change = s.propagated[bit]
        self.assertEqual((change["kind"], change["from"], change["to"]), ("repeat_keyword", 2, 4))
        self.assertFalse(s.valid(bit))
        self.assertFalse(Space(base, programs, propagate=True, repeat_calls=False).propagated)
        r = score(s, {plain: 1, a: 3, b: 5, expected: 7})
        self.assertEqual(r["trace"][-1]["decision"]["arm"], "repeat_keyword")
        self.assertEqual(s.render(r["winner"])["p.py"], expected)
        self.assertEqual(s.inputs(r["winner"]), s.originals[0])
        from mosaic.propagation import proposals

        one, two = s.originals
        for rows, unknown in (
            ({0: 1, one: 3, two: 3}, {}),
            ({0: 1, one: 3, two: 5}, {one: 2}),
            ({0: 1, one: 3, two: 5}, {two: 2}),
            ({0: 3, one: 3, two: 5}, {}),
        ):
            self.assertFalse(list(proposals(s, rows, unknown, 7)))

    def test_keyword_repetition_respects_the_destination_and_scope(self):
        def sites(later, source="env.make()", keyword="dry=True"):
            text = (
                "def run(env, data):\n    δ = 0\n    env.δ = "
                + source
                + "\n"
                + later
                + "\n    return env.δ\n"
            )
            one = text.replace(source, source[:-1] + keyword + ")", 1)
            two = one.replace("δ = 0", "δ = 1")
            base, *inputs = table(text, one, two)
            return Space(base, inputs, propagate=True)

        for later in (
            "    other.δ = env.make(data)",
            "    env.x = env.make(data)",
            "    env.δ = other.make(data)",
            "    env.δ = env.make(data, dry=False)",
            "    env.δ = env.make(**data)",
            "    env.δ = env.make(x for x in data)",
            "    def inner():\n        env.δ = env.make(data)",
            "    env.δ = env.make(data)\n    env.δ = env.make(42)",
        ):
            self.assertFalse(sites(later).propagated, later)
        later = "    env.δ = env.make(data,)"
        self.assertFalse(sites(later, keyword="dry=run()").propagated)
        s = sites(later)
        (bit,) = s.propagated
        self.assertIn("env.make(data,dry=True)", s.render(s.close(bit))["p.py"])

    def test_keyword_only_on_complementary_sites(self):
        plain = """def render(raw):
    return show(raw)
def preview():
    return show()
"""
        first = plain.replace("show(raw)", "show(raw, color='teal')")
        second = plain.replace("show()", 'show(color="teal")').replace("preview", "sample")
        expected = plain.replace("show(raw)", "show(raw, color='teal')").replace(
            "show()", 'show(color="teal")'
        )
        base, *inputs = table(plain, first, second)
        space = Space(base, inputs, propagate=True)
        result = score(space, {plain: 1, first: 3, second: 5, expected: 7})
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "keyword")
        self.assertEqual(space.render(result["winner"])["p.py"], expected)
        self.assertEqual(len(list(bits(space.inputs(result["winner"])))), 2)
        from mosaic.propagation import proposals

        a, b = space.originals
        self.assertEqual(list(proposals(space, {0: 1, a: 3, b: 5}, {b: 4}, 7)), [])
        self.assertEqual(list(proposals(space, {0: 1, a: 3, b: 3}, {}, 7)), [])

    def test_lift_a_guarded_conversion_but_never_a_call_on_another_value(self):
        plain = """def read(δ, items):
    "Names may span multiple bytes"
    pos = 0
    return items[δ + pos]
"""
        first = plain.replace("    return", "    if callable(δ):\n        δ = int(δ)\n    return")
        other = plain.replace("    pos", "    if hasattr(δ, 'n'):\n        δ = δ.n\n    pos")
        expected = plain.replace("    return", "    δ = int(δ)\n    return")
        base, *inputs = table(plain, first, other)
        space = Space(base, inputs, propagate=True)
        result = score(space, {plain: 1, first: 1, other: 1, expected: 3}, 2)
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "lift")
        self.assertEqual(space.render(result["winner"])["p.py"], expected)
        self.assertEqual(space.inputs(result["winner"]), space.originals[0])
        self.assertFalse(Space(base, inputs, propagate=True, project=False).propagated)
        self.assertFalse(Space(base, inputs[:1], propagate=True).propagated)
        self.assertFalse(Space(base, table(first, first), propagate=True).propagated)
        for bad in ("int(pos)", "int(δ, 10)", "δ()", "int(δ) if pos else δ"):
            self.assertFalse(
                Space(base, table(first.replace("int(δ)", bad), other), propagate=True).propagated
            )

    def test_independent_scopes_do_not_support_a_conversion(self):
        plain = "def f(x):\n    return x\n\ndef g(x):\n    return x\n"
        one = plain.replace(
            "    return x", "    if callable(x):\n        x = int(x)\n    return x", 1
        )
        other = plain.replace("def g(x):", "def g(x):\n    if x:\n        x = x.value")
        base, *inputs = table(plain, one, other)
        self.assertFalse(Space(base, inputs, propagate=True).propagated)

    def test_shadowed_field_read_with_a_split_identifier(self):
        plain = """class View:
    def __init__(self, spec):
        self.name = spec.name

def make(spec, amount):
    view = View(spec)
    validate(view)
    return use(amount)
"""
        keep = plain.replace(
            "self.name = spec.name", "self.name = spec.name\n        self.amount = spec.amount"
        )
        expected = keep.replace("use(amount)", "use(view.amount)")
        faulty = expected.replace("    validate", "    view.amount = amount\n    validate")
        base, one = table(plain, faulty)
        s = Space(base, [one], propagate=True)
        result = score(s, {plain: 1, faulty: 1, expected: 3}, 2)
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "overwrite")
        self.assertEqual(s.render(result["winner"])["p.py"], expected)
        self.assertTrue(any(e.text == "view." for e in s.items.values()))
        from mosaic.propagation import proposals

        for invalid in (
            faulty.replace("use(view.amount)", "use(amount)"),
            faulty.replace("use(view.amount)", "use('view.amount')"),
        ):
            t = Space(base, table(invalid), propagate=True)
            self.assertEqual(list(proposals(t, {0: 1, t.originals[0]: 1}, {}, 3)), [])

        # When the assignment and read are one inseparable edit, removing
        # that entire hunk would also remove the use we want to preserve.
        joined = [t.replace("    validate(view)\n", "") for t in (plain, faulty)]
        base, one = table(*joined)
        t = Space(base, [one], propagate=True)
        self.assertEqual(list(proposals(t, {0: 1, t.originals[0]: 1}, {}, 3)), [])
