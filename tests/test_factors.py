"""Cross-check the overlap join by full enumeration on small tables."""

import random
import unittest

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.factors import join


def grid(n):
    base = {str(i): None for i in range(n)}
    return Space(base, [{**base, key: "on"} for key in base])


class FactorTests(unittest.TestCase):
    def test_absence_is_a_binding(self):
        space = grid(3)
        a, b, c = space.originals
        scopes = {"left": ["0", "1"], "right": ["1", "2"]}
        rows = {0: 0, a: 1, b | c: 2}
        self.assertEqual(list(join(space, list(scopes), scopes, rows, {}, set(rows))), [])
        rows[c] = 2
        (proposal,) = list(join(space, list(scopes), scopes, rows, {}, set(rows)))
        self.assertEqual(proposal[0], a | c)
        self.assertEqual([r["mask"] for r in proposal[1]["sources"]], [a, c])
        self.assertEqual(list(join(space, list(scopes), scopes, rows, {c: 2}, set(rows))), [])

    def test_grouped_tests_must_all_be_measured(self):
        space = grid(2)
        a, b = space.originals
        scopes = {"x": ["0"], "y": ["0"], "z": ["1"]}
        for v, unknown in ((1, {}), (2, {}), (3, {a: 1}), (3, {a: 2})):
            rows = {0: 0, a: v, b: 4}
            self.assertFalse(list(join(space, list(scopes), scopes, rows, unknown, set(rows))))
        rows = {0: 0, a: 3, b: 4}
        self.assertEqual(
            [m for m, _ in join(space, list(scopes), scopes, rows, {}, set(rows))], [a | b]
        )

    def test_no_join_can_override_joint_results_or_dependencies(self):
        space = grid(4)
        a, b, c, d = space.originals
        names = ["a", "b", "all"]
        scopes = {"a": ["0"], "b": ["1"]}

        # The two component checks pass at a|b. The integrated check also needs c.
        def observe(tree, role):
            bits = sum(1 << int(k) for k, v in tree.items() if v)
            return {"passed": bits & 3 | (4 if bits == a | b | c else 0)}

        result = solve(space, names, observe, isolate=scopes, budget=4)
        self.assertEqual(result["winner"], a | b | c)
        self.assertEqual(result["trace"][-2]["passed"], 3)
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "join")
        self.assertEqual(result["attempts"], 2)
        self.assertNotIn(d, [r["decision"].get("other_edits") for r in result["trace"]])
        rejected = solve(space, names, observe, isolate=scopes, budget=1)
        self.assertIsNone(rejected["winner"])
        space.needs.append((a, d))
        rows = {0: 0, c: 0, d: 0, a: 1, b: 2}
        proposals = list(join(space, names, scopes, rows, {}, set(rows)))
        self.assertEqual([m for m, _ in proposals], [a | b | d])

    def test_matches_brute_force_on_overlapping_and_cyclic_domains(self):
        rng = random.Random(893)
        space = grid(5)
        for _ in range(100):
            scopes = {str(i): [str(i), str((i + 1) % 5)] for i in range(5)}
            axes = [space.paths[str(i)] | space.paths[str((i + 1) % 5)] for i in range(5)]
            masks = rng.sample(range(32), 13)
            table = {
                (i, m & group): rng.choice((True, False))
                for i, group in enumerate(axes)
                for m in masks
            }
            rows = {
                m: sum((1 << i) for i, axis in enumerate(axes) if table[i, m & axis]) for m in masks
            }
            missing = {m: rng.randrange(32) for m in masks}
            optimistic = {m: rows[m] | missing[m] for m in rows}
            expected = set()
            good = [
                {m & axis for m in masks if rows[m] & (1 << i) and not missing[m] & (1 << i)}
                for i, axis in enumerate(axes)
            ]
            for candidate in range(32):
                if candidate not in rows and all(
                    candidate & axis in allowed for axis, allowed in zip(axes, good, strict=True)
                ):
                    expected.add(candidate)
            actual = list(join(space, list(scopes), scopes, optimistic, missing, set(rows)))
            self.assertEqual({m for m, _ in actual}, expected)
            self.assertEqual(len(actual), len(expected))

    def test_many_dirty_workers_fit_in_one_trial(self):
        # Each observed pair supplies one clean file and one conflicting value.
        n = 14
        base = {str(i): None for i in range(n)}
        originals = [{**base, str(i): "good", str((i + 1) % n): "bad"} for i in range(n)]
        scopes = {p: [p] for p in base}
        space = Space(base, originals)

        def observe(tree, role):
            good = sum(1 << int(p) for p, v in tree.items() if v == "good")
            return {"passed": good | ((1 << n) if good.bit_count() == n else 0)}

        result = solve(space, [*scopes, "joint"], observe, budget=1, isolate=scopes)
        self.assertEqual(result["status"], "recovered")
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(set(space.render(result["winner"]).values()), {"good"})
        self.assertFalse(
            any(
                space.valid(x | y)
                for x, y in zip(space.originals, space.originals[1:], strict=False)
            )
        )
