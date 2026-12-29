"""Repeated files may share analysis but keep their positions and every origin."""

import unittest
from unittest.mock import patch

from mosaic import edits, search
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.search import METHODS, Planner


class PlanningTests(unittest.TestCase):
    def test_analyze_distinct_versions_once_per_space(self):
        base = {"x.py": "x = 0\n", "y.py": "y = 0\n", "a.py": None}
        changed = {**base, "x.py": "x = 1\n"}
        further = {**changed, "y.py": "y = 2\n"}
        with (
            patch.object(edits, "edits", wraps=edits.edits) as align,
            patch.object(edits, "_bindings", wraps=edits._bindings) as parse,
        ):
            s = Space(
                base, [base, changed, further, changed], fragments=[{"x.py": changed["x.py"]}]
            )
            self.assertEqual(align.call_count, 2)
            self.assertEqual(parse.call_count, 0)
        self.assertEqual(s.originals, [0, 1, 3, 1])
        self.assertEqual(s.fragments, [1])
        self.assertEqual(s.render(3), further)
        self.assertEqual(Space(further, [changed]).render(1), changed)

    def test_definitions_in_later_snapshots_and_fragments(self):
        for code in (
            "def α(): pass\n",
            "class α: pass\n",
            "import math as α\n",
            "from module import α\n",
            "α\t= 2\n",
            "async def α(): pass\n",
        ):
            with self.subTest(code=code):
                base = {"a.py": None, "b.py": None}
                user = {**base, "a.py": "print(α)\n"}
                provider = {"b.py": code}
                s = Space(base, [user, user], fragments=[provider, provider])
                a, b = s.originals[0], s.fragments[0]
                self.assertEqual(s.hints[a], b)
                self.assertEqual(s.close(a), a | b)
                invalid = Space(base, [user], fragments=[{"b.py": code + "(\n"}])
                self.assertFalse(invalid.hints)
                # A reference to an existing binding must stay independent.
                old = {**base, "a.py": "α = False\n"}
                defined = Space(
                    old, [{**old, "a.py": "α = False\nprint(α)\n"}], fragments=[provider]
                )
                self.assertFalse(defined.hints)

    def test_skip_unused_sampling_and_keep_first_choice_order(self):
        base = {str(n): None for n in range(14)}
        variants = [{**base, path: "yes"} for path in base]
        space = Space(base, variants)
        with patch.object(search, "_sample", wraps=search._sample) as sampling:
            picked = solve(space, ["a"], lambda t, role: {"passed": int(role == "input")})
            self.assertEqual(picked["status"], "selected")
            sampling.assert_not_called()
        for method in METHODS:
            with self.subTest(method=method):
                eager = Planner(space, 7, method, 378)
                lazy = Planner(space, 7, method, 378)
                self.assertEqual(bool(eager.fallback), method != "consensus")
                seen = set(space.originals) | {0}
                rows = {m: i % 7 for i, m in enumerate(sorted(seen))}
                for _ in range(3):
                    choice = eager.choose(rows, seen)
                    self.assertEqual(choice, lazy.choose(rows, seen))
                    if choice:
                        seen.add(choice[0])
                        rows[choice[0]] = 3
                self.assertEqual(eager.rng.getstate(), lazy.rng.getstate())
