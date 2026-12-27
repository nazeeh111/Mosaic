"""Exercise prefix stopping, attribution and abstentions without any external runner."""

import itertools
import random
import unittest

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.influence import on_demand, proposals


class OnDemandTests(unittest.TestCase):
    def test_an_empty_region_on_the_unseen_side_cannot_contribute(self):
        space = Space({"x": None, "y": None}, [{"x": "one", "y": "two"}])
        (parent,) = space.originals
        calls = []
        rows = {0: 1, parent: 6}
        actual = list(on_demand(space, rows, [parent, 0], lambda m: calls.append(m) or {}))
        self.assertEqual(calls, [parent])
        self.assertEqual(actual, [])
        self.assertEqual(actual, list(proposals(space, rows, {0: {"x": {1: 1}}, parent: {}})))

    def test_budget_stops_before_pulling_the_next_profile(self):
        base = dict.fromkeys("xyz", "0")
        versions = [{**base, p: "1"} for p in base]
        space = Space(base, versions)
        values = [3, 12, 4]

        def run(eager):
            profiled = []

            def measure(tree, role):
                return {"passed": values[versions.index(tree)] if tree in versions else 0}

            def observe(tree, passed):
                profiled.append(versions.index(tree))
                return {p: {1: v} for p, v in zip(base, values)}

            trial = solve(
                space, list("abcd"), measure, budget=1, coverage=observe, eager_profiles=eager
            )
            self.assertEqual(trial["attempts"], 1)
            self.assertIsNone(trial["winner"])
            self.assertEqual(trial["trace"][-1]["decision"]["arm"], "transfer")
            return trial["trace"], profiled

        old, all_profiles = run(True)
        new, requested = run(False)
        self.assertEqual(old, new)
        self.assertEqual(all_profiles, [0, 1, 2])
        self.assertEqual(requested, [0, 1])

    def test_ties_mixed_footprints_conflicts_and_omitted_observations(self):
        rng = random.Random(702)
        base = {"a": "0", "b": "0", "c": "0"}
        versions = [
            dict(zip(base, values)) for values in itertools.product(("0", "1", "2"), repeat=3)
        ]
        streams = 0
        for n in range(180):
            s = Space(
                base, rng.sample(versions, rng.randrange(1, 10)), {"a": ["b"]} if n % 2 else {}
            )
            rows = {m: rng.randrange(8) for m in {0, *s.originals} if s.valid(m)}
            if n % 3 == 0:
                # Other measured proposals are ineligible as parents.
                rows.setdefault(s.full, 1)
            eligible = sorted(
                {0, *s.originals} & rows.keys(), key=lambda m: (-rows[m].bit_count(), m)
            )
            profiles = {
                m: {p: {1: rng.randrange(8)} for p in base} for m in eligible if rng.randrange(5)
            }
            expected = list(proposals(s, rows, profiles))
            visited = []

            def observe(m, profiles=profiles, visited=visited):
                self.assertNotIn(m, visited)
                visited.append(m)
                return profiles.get(m)

            got = list(on_demand(s, rows, eligible, observe))
            self.assertEqual(got, expected)
            streams += bool(got)
        self.assertGreater(streams, 20)
