"""Check the inference boundary independently of the Python test adapters."""

from __future__ import annotations

import ast
import contextlib
import itertools
import random
import unittest

from mosaic.context_probe import Context, columns, observations
from mosaic.cuts import Joint, request, select
from mosaic.edits import Space, bits
from mosaic.engine import solve
from mosaic.preservation import trials
from mosaic.restoration import Programs, _overlaps
from mosaic.splices import Site, Span, locate
from mosaic.workspace import digest


def source(body):
    return {"price.py": body}


def facts(paths, attributes, **local):
    return list(observations(columns(paths, attributes), local, set()))


def one(name="x"):
    span = Span(0, 1, 1)
    return Site("a.py", "f", "expression", (span, span), (name,))


class Safety(unittest.TestCase):
    def test_does_not_call_project_hooks(self):
        called = []

        class Private:
            def __bool__(self):
                called.append("truth")
                return True

            def __repr__(self):
                called.append("repr")
                return "strange"

            def __eq__(self, other):
                called.append("eq")
                return True

            @property
            def ip(self):
                called.append("property")
                raise ValueError

            def __getattr__(self, attr):
                called.append(attr)
                return True

        terms = columns(["x", "x.ip", "x.other"], ["x.ip", "x.other"])
        valid, _ = observations(terms, {"x": Private()}, set())
        self.assertEqual(called, [])
        for i, (op, path, _) in enumerate(terms):
            if op == "truth" or "." in path:
                self.assertFalse(valid >> i & 1)

    def test_cannot_generate_a_shadowed_builtin(self):
        terms = columns(["x"], [])
        valid, _ = observations(terms, {"x": []}, {"type"})
        for i, (op, *_rest) in enumerate(terms):
            if op in ("type", "subtype"):
                self.assertFalse(valid >> i & 1)

    def test_overflow_and_missing_are_not_negative_votes(self):
        site = one()
        for left in (None, [[0, 0]]):
            _, d = select([site], {"0": {"0": left, "1": [[1, 1]]}}, 1, ["a", "b"])
            self.assertEqual(d["cuts"], 0)
        for bogus in ([[1, 2]], [[True, False]], [[1, 1], [1, 1]], [], [[2, 1]]):
            with self.assertRaises(ValueError):
                select([site], {"0": {"1": bogus}}, 1, ["a", "b"])

    def test_trace_never_exports_input_text(self):
        from pathlib import Path

        fn = Path.cwd() / "changed.py"
        trace = Context(Path.cwd(), [["changed.py", "label", 2, ["name"], []]])
        ns = {}
        exec(compile("def label(name):\n    return name.upper()\n", str(fn), "exec"), ns)  # noqa: S102 - fixed fixture
        with trace.test(0):
            ns["label"]("confidential")
        self.assertNotIn("confidential", repr(trace.data))
        self.assertIn("0", trace.data)
        with trace.test(1):
            for _ in range(300):
                ns["label"]("only a sample")
        self.assertIsNone(trace.data["0"]["1"])

    def test_shared_context_explanation_matches_brute_force(self):
        rng = random.Random(91)
        names = [str(i) for i in range(7)]
        for _ in range(100):
            seen = [{rng.randrange(4) for _ in range(rng.randrange(1, 5))} for _ in names]
            rows = {n: [[3, v] for v in sorted(seen[i])] for i, n in enumerate(names)}
            _, summary = select([one()], {"0": rows}, 0b11111, names)
            reported = {int(r["failure"]): r for r in summary["blocked"]}
            for f in (5, 6):
                possible = [
                    items
                    for size in range(1, 6)
                    for items in itertools.combinations(range(5), size)
                    if seen[f] <= set().union(*(seen[i] for i in items))
                ]
                self.assertEqual(f in reported, bool(possible))
                if possible:
                    row = reported[f]
                    self.assertTrue(row["minimum"])
                    self.assertEqual(len(row["shared_with"]), len(possible[0]))
                    self.assertIn(tuple(map(int, row["shared_with"])), possible)


class Alignment(unittest.TestCase):
    def test_utf8_and_windows_newlines(self):
        before = "def f(x):\r\n    return 'π' + x.lower()\r\n"
        after = before.replace("lower", "upper")
        (site,) = (s for s in locate(source(before), source(after)) if s.kind == "expression")
        self.assertEqual(site.spans[1].read(after), "x.upper")
        code = site.render((source(before), source(after)), 1, "x is None")["price.py"]
        self.assertIn("'π' + (x.upper if x is None else x.lower)()", code)
        self.assertEqual(code.count("\r\n"), 2)
        ast.parse(code)

    def test_no_nested_dynamic_scope_rewrite(self):
        code = "def f(x):\n    return locals()[x]\n"
        new = code.replace("locals()", "globals()")
        self.assertFalse(any(request(locate(source(code), source(new)))))

    def test_preserve_physical_multiline_literals(self):
        old = "def f(v):\n    return v\n"
        new = old.replace("return", 'a = """one\\n\\ntwo"""\n    return').replace("\\n", "\n")
        self.assertFalse(any(request(locate(source(old), source(new)))))

    def test_two_repeated_boundary_blocks_are_removed_together(self):
        a = "def f(x):\n    'check'\n"
        b = "        return 3\n    return 1\n"
        base = a + "    if x == 1:\n" + b
        wanted = a + "    if x in (1, 2):\n" + b
        worker = a + wanted + b
        code, parts = _overlaps(base, worker)
        self.assertEqual(code, wanted)
        self.assertEqual(len(parts), 2)
        self.assertIsNone(_overlaps(base, wanted))

    def test_semantic_deduplication_is_only_a_search_filter(self):
        seen = Programs((source("p = 0"), source("p = 1")))
        self.assertFalse(seen.fresh(source("p=(0) # try again")))
        self.assertTrue(seen.fresh(source("p=2")))
        self.assertFalse(seen.fresh(source("p=(")))
        self.assertEqual(len(seen.skipped), 1)

    def test_registered_tree_is_an_atomic_choice(self):
        base = {"x.py": "x = 0\n", "y.py": "y = 0\n"}
        donor = {"x.py": "x = 1\n", "y.py": "y = 1\n"}
        trial = {"x.py": "x = 2\n", "y.py": "y = 3\n"}
        space = Space(base, [donor])
        (original,) = space.originals
        first = space.register(trial, original)
        second = space.register({**trial, "y.py": "y = 4\n"}, original)
        self.assertEqual(space.render(original), donor)
        self.assertEqual(space.render(first), trial)
        self.assertEqual(space.inputs(first), original)
        self.assertTrue(space.valid(first) and space.valid(second))
        self.assertFalse(space.valid(first | original) or space.valid(first | second))
        self.assertFalse(any(space.valid(m) for m in bits(first)))


class Interventions(unittest.TestCase):
    def test_failing_check_can_visit_shared_and_distinct_contexts(self):
        s = one()
        classes = [facts(s.paths, (), x=v) for v in ([], ())]
        data = {"0": {"0": [classes[0]], "1": sorted(classes)}}
        options, info = select([s], data, 1, ["pass", "fail"])
        self.assertEqual(info["cuts"], 1)
        choice = next(options)
        self.assertIn("type(x)", choice.guard)

    def test_single_conjunction_can_be_necessary(self):
        s = Site("s.py", "f", "expression", (Span(0, 1, 1),) * 2, ("x", "y"))

        def seen(x, y):
            return [facts(s.paths, (), x=x, y=y)]

        data = {"0": {"0": seen(False, True), "1": seen(True, False), "2": seen(True, True)}}
        options, info = select([s], data, 0b011, ["a", "b", "c"])
        self.assertEqual(info["cuts"], 1)
        self.assertIn(" or ", next(options).guard)

    def test_two_sites_needed_for_disjoint_regressions(self):
        old = "def f(x):\n    return x.a\n\ndef g(x):\n    return x.b\n"
        new = old.replace("x.a", "x.a2").replace("x.b", "x.b2")
        versions = source(old), source(new)
        sites = locate(*versions)

        class Old:
            a = 1
            b = 2

        class New(Old):
            a2 = 3
            b2 = 4

        observations = {}
        for i, s in enumerate(sites):
            if s.kind == "expression":
                observations[str(i)] = {
                    "0": [facts(s.paths, s.attributes, x=New())],
                    "1" if s.owner == "f" else "2": [facts(s.paths, s.attributes, x=Old())],
                }
        options, info = select(sites, observations, 1, ["new", "old-f", "old-g"])
        self.assertEqual(info["cuts"], 1)
        joint = next(options)
        self.assertIsInstance(joint, Joint)
        ns = {}
        exec(joint.render(versions, sites)["price.py"], ns)  # noqa: S102 - fixed fixture
        for obj, answer in ((Old(), [1, 2]), (New(), [3, 4])):
            self.assertEqual([ns["f"](obj), ns["g"](obj)], answer)

    def test_two_workers_can_supply_both_sides_even_when_base_fails_everything(self):
        template = "def f(x):\n    return x.{}\n"
        base, first, second = (source(template.format(k)) for k in ("old", "cost", "total"))

        class Old:
            cost = 3

        class New:
            total = 4

        def observe(tree, role):
            ns = {}
            exec(tree["price.py"], ns)  # noqa: S102 - fixed fixture
            score = 0
            for i, value in enumerate((Old(), New())):
                with contextlib.suppress(AttributeError):
                    score |= int(ns["f"](value) == 3 + i) << i
            return {"passed": score}

        def trace(tree, spec):
            index = next(i for i, x in enumerate(spec) if x)
            paths, attrs = spec[index][3:5]
            rows = {str(i): [facts(paths, attrs, x=v)] for i, v in enumerate((Old(), New()))}
            checks = {
                k: bool(observe(tree, "trace")["passed"] >> i & 1) for i, k in enumerate(("a", "b"))
            }
            return {"checks": checks, "hits": {str(index): rows}}, {}

        space = Space(base, [first, second])
        result = solve(
            space, ["a", "b"], observe, method="preserve", screen_python=True, context=trace
        )
        self.assertEqual(result["status"], "recovered")
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(space.inputs(result["winner"]), space.originals[0] | space.originals[1])
        self.assertNotIn(
            digest(space.render(result["winner"])), set(map(digest, [base, first, second]))
        )

    def test_profile_drift_is_never_a_failure_bit(self):
        a = source("def f(x):\n    return x.a\n")
        b = source("def f(x):\n    return x.b\n")

        def drift(tree, spec):
            return {"checks": {"a": False, "b": False}}, {}

        with self.assertRaisesRegex(ValueError, "verdict"):
            list(trials((a, b), 1, 2, ["a", "b"], drift, {}))
