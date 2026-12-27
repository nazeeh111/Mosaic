import random
import unittest

from mosaic.diagnosis import diagnose, explain, transversals
from mosaic.edits import Space
from mosaic.search import Planner, fit


class SearchTests(unittest.TestCase):
    def test_independent_tokens_and_conflict(self):
        base = {"x": "return (0, 0)\r\n"}
        space = Space(base, [{"x": f"return ({a}, {b})\r\n"} for a, b in [(1, 0), (0, 2), (3, 0)]])
        a, b, c = space.originals
        self.assertEqual(space.render(a | b)["x"], "return (1, 2)\r\n")
        self.assertFalse(space.valid(a | c))
        self.assertEqual(len(space.universe()[0]), 6)
        self.assertTrue(space.universe()[1])
        self.assertFalse(space.universe(5)[1])

    def test_unsupported_mixing_and_reconstruction(self):
        base = {"x": "one\ntwo\n", "lib.py": None}
        a = {"x": None, "lib.py": None}
        b = {"x": "one\nTWO\n", "lib.py": ""}
        space = Space(base, [a, b], {"x": ["lib.py"]})
        self.assertFalse(space.valid(space.originals[0]))
        self.assertFalse(space.valid(space.full))
        self.assertEqual(space.render(space.originals[1]), b)
        self.assertEqual(set(space.universe()[0]), {i for i in range(8) if space.valid(i)})

    def test_python_provider(self):
        s = Space(
            {"x.py": "x = 1\n", "util.py": None},
            [
                {"x.py": "x = new(1)\n", "util.py": None},
                {"x.py": "x = 1\n", "util.py": "def new(v): return v+1\n"},
            ],
        )
        self.assertEqual(s.close(s.originals[0]), s.full)
        self.assertTrue(s.valid(s.originals[0]))

    def test_signed_contrast_can_remove_a_regression(self):
        rows = {0: 4, 3: 1, 6: 2, 2: 0}
        s = Space({"x": "a b c"}, [{"x": "A B c"}, {"x": "a B C"}, {"x": "a B c"}])
        choice, why = Planner(s, 7).choose(rows, set(rows))
        self.assertEqual((choice, why["arm"]), (5, "explain"))
        self.assertTrue(any(r.absent for r in explain(rows, 4)))
        # Counterexamples invalidate every old prediction they contradicted.
        for rule in explain({**rows, 5: 0}, 1):
            self.assertFalse(rule.matches(5))

    def test_residual_is_not_necessarily_an_impossible_individual(self):
        report = diagnose({0: 0, 1: 1, 2: 2}, ["left", "right"], True)
        self.assertEqual(report["missing"], ["right"])
        self.assertEqual(report["incompatible"], ["left", "right"])
        self.assertEqual(report["drop_witnesses"], {"left": 2, "right": 1})
        self.assertIsNone(diagnose({1: 3}, ["a", "b"], False))

    def test_hitting_sets_against_brute_force_and_truncated_soundness(self):
        rng = random.Random(392)
        for _ in range(200):
            edges = [rng.randrange(1, 128) for _ in range(9)]

            def covers(i, edges=edges):
                return all(i & e for e in edges)

            wanted = {
                i
                for i in range(128)
                if covers(i) and not any(covers(i ^ (1 << b)) for b in range(7) if i & (1 << b))
            }
            hits, complete = transversals(edges, 256)
            self.assertTrue(complete)
            self.assertEqual(set(hits), wanted)
            self.assertTrue(set(transversals(edges, 1, 3)[0]) <= wanted)

    def test_finite_search_never_confuses_budget_and_proof(self):
        s = Space({"a": "0 0 0 0"}, [{"a": "1 1 1 1"}])
        for method in ("adaptive", "frozen", "smallest", "random", "greedy", "evolve"):
            planner = Planner(s, 7, method)
            rows = {0: 1, 15: 2}
            self.assertFalse(planner.exhausted(rows))
            for _ in range(14):
                m, _ = planner.choose(rows, set(rows))
                self.assertNotIn(m, rows)
                rows[m] = m % 7
            self.assertTrue(planner.exhausted(rows))
            self.assertIsNone(planner.choose(rows, set(rows)))

    def test_learned_order_and_duplicate_protection(self):
        case = {"task": "t1", "votes": {"separable": {"merge": True, "explain": False}}}
        self.assertEqual(fit([case])["order"]["separable"][0], "merge")
        with self.assertRaises(ValueError):
            fit([case, case])

    def test_randomized_round_trip(self):
        words = ["a", "b", "\r\n", "é", " ", "->", "\n", "😀"]
        rng = random.Random(991)
        for _ in range(250):
            strings = ["".join(rng.choices(words, k=rng.randrange(15))) for _ in range(4)]
            s = Space({"a": strings[0]}, [{"a": v} for v in strings[1:]])
            for i, value in zip(s.originals, strings[1:]):
                self.assertEqual(s.render(i)["a"], value)

    def test_inverse_with_unique_anchor(self):
        base = {"x": "if flag:\n    val = convert(value)\n"}
        inputs = [
            {"x": "if flag is set:\n    val = convert(value)\n"},
            {"x": "val = convert(value) if flag is set else default\n"},
        ]
        s = Space(base, inputs)
        self.assertEqual(len(s.recipes), 1)
        inv = next(iter(s.recipes))
        self.assertEqual(s.render(inv)["x"], "val = convert(value) if flag else default\n")
        self.assertEqual(s.inputs(inv), sum(s.originals))
        self.assertFalse(Space(base, inputs, expand=False).recipes)
        inputs[1] = {"x": "val = convert(value) if other is set else default\n"}
        self.assertFalse(Space(base, inputs).recipes)

    def test_pair_delimiters_but_allow_inner_edit(self):
        s = Space(
            {"file.py": "start = x\n"},
            [{"file.py": "start = max(0, x)\n"}, {"file.py": "start = y\n"}],
        )
        self.assertEqual(len(s.wrappers), 2)
        self.assertEqual(s.render(s.full)["file.py"], "start = max(0, y)\n")
        self.assertEqual(len(s.universe()[0]), 4)
        for bit in s.wrappers:
            self.assertFalse(s.valid(bit))
            self.assertEqual(s.close(bit), s.originals[0])
            self.assertEqual(s.drop(s.full, bit), s.originals[1])

    def test_existing_binding_prevents_cross_module_dependency(self):
        base = {"a.py": "import os\nx=1\n", "b.py": ""}
        s = Space(
            base, [{**base, "a.py": "import os\nx=os.name\n"}, {**base, "b.py": "import os\n"}]
        )
        self.assertFalse(s.hints)

    def test_syntax_orders_but_does_not_drop_candidates(self):
        s = Space({"one.py": "x=1\n"}, [{"one.py": "x=)\n"}, {"one.py": "x=2\n"}])
        a, b = s.originals
        self.assertFalse(s.parses(a))
        self.assertTrue(s.parses(b))
        self.assertTrue(s.valid(a))

    def test_new_policy_uses_only_arms_available_in_context(self):
        receipt = {
            "task": "a",
            "votes": {
                "blind+paired": {"matched": False, "global": True},
                "separable": {"merge": True, "subtract": False},
            },
        }
        policy = fit([receipt])
        self.assertEqual(policy["order"]["blind+paired"], ["global", "neighbor", "matched"])
        self.assertEqual(policy["order"]["separable"][0], "merge")
        s = Space({"x": "a b c"}, [{"x": "A b c"}, {"x": "a B c"}, {"x": "a b C"}])
        observed = {0: 0, 1: 1, 2: 1, 4: 0}
        candidate, why = Planner(s, 3, policy=policy["order"]).choose(observed, set(observed))
        self.assertEqual(why["arm"], "global")
        self.assertEqual(why["context"], "blind+paired")
        self.assertNotIn(candidate, observed)

    def test_derived_edit_applied_before_later_ordinary_donor(self):
        source = "if flag:\n    val = convert(value)\nz = 0\n"
        s = Space(
            {"x": source},
            [
                {"x": source.replace("flag:", "flag is set:")},
                {"x": "val = convert(value) if flag is set else default\nz = 0\n"},
                {"x": source.replace("z = 0", "z = 1")},
            ],
        )
        chosen = next(iter(s.recipes)) | s.originals[2]
        self.assertEqual(
            s.render(chosen)["x"], "val = convert(value) if flag else default\nz = 1\n"
        )

    def test_independent_guard_and_return_value(self):
        def fn(guard="", value=""):
            extra = f"    if {guard}:\n        return {value}\n" if guard else ""
            return {"p.py": "def f(n):\n" + extra + "    return n\n"}

        s = Space(fn(), [fn("n < 0", "1"), fn("n < 3", "0")])
        self.assertEqual(len(s.swaps), 2)
        rows = {0: 2, s.originals[0]: 3, s.originals[1]: 4}
        mask, why = Planner(s, 7).choose(rows, set(rows))
        self.assertEqual(why["arm"], "exchange")
        self.assertIn(s.render(mask), [fn("n < 0", "0"), fn("n < 3", "1")])
        self.assertEqual(s.inputs(mask), sum(s.originals))
        self.assertFalse(Space(fn(), [fn("n < 0", "1"), fn("n < 3", "0")], expand=False).swaps)

    def test_guard_exchange_on_executable_inputs(self):
        from mosaic.engine import solve

        def program(guard="", value=None):
            body = f"    if {guard}:\n        return {value}\n" if guard else ""
            return {"clamp.py": "# Ω\r\ndef clamp(n):\n" + body + "    return n\n"}

        def outcomes(tree, _):
            namespace = {}
            exec(tree["clamp.py"], namespace)  # noqa: S102 - four fixture expressions
            values = [namespace["clamp"](v) == max(0, v) for v in (-2, 1, 4)]
            return {"passed": sum(int(ok) << i for i, ok in enumerate(values))}

        work = [program("n < 0", 1), program("n < 3", 0)]
        for snapshots in (work, work[::-1]):
            s = Space(program(), snapshots)
            result = solve(s, ["negative", "low", "high"], outcomes, budget=3)
            self.assertEqual(result["status"], "recovered")
            self.assertEqual(s.render(result["winner"]), program("n < 0", 0))
            self.assertEqual(result["trace"][-1]["decision"]["arm"], "exchange")
            self.assertTrue(all(t["passed"] != 7 for t in result["trace"][:-1]))

    def test_bounded_exchange_is_permutation_invariant(self):
        prefix = "def decide(v):\n"
        base = {"d.py": prefix + "    return v\n"}
        cases = [
            {"d.py": prefix + f"    if v <= {k}:\n        return {k + 2}\n    return v\n"}
            for k in range(14)
        ]
        first = Space(base, cases)
        last = Space(base, cases[::-1])
        self.assertEqual(64, len(first.swaps))
        self.assertEqual(first.items, last.items)
        self.assertEqual(first.swaps, last.swaps)

    def test_never_exchange_guards_across_functions(self):
        def fn(a="", b=""):
            return {"p.py": f"def one(x):\n{a}    return x\ndef two(x):\n{b}    return x\n"}

        s = Space(
            fn(),
            [fn(a="    if x < 0:\n        return 1\n"), fn(b="    if x < 3:\n        return 0\n")],
        )
        self.assertFalse(s.swaps)
