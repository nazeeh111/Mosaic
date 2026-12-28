import itertools
import random
import unittest

from mosaic.diagnosis import contributors


class ContributorTests(unittest.TestCase):
    def check_assignment(self, sources):
        result = contributors(sources)
        self.assertEqual(
            sorted(edit for v in result["by_run"].values() for edit in v), sorted(sources)
        )
        for run, edits in result["by_run"].items():
            for edit in edits:
                self.assertIn(run, sources[edit])
            self.assertTrue(any(set(sources[e]) & result["by_run"].keys() == {run} for e in edits))
        return result

    def test_covers_against_every_worker_subset(self):
        rng = random.Random(971)
        for i in range(180):
            names = list("abcdefg")[: 1 + i % 7]
            sources = {
                str(1 << j): rng.sample(names, rng.randint(1, len(names)))
                for j in range(rng.randrange(13))
            }
            actual = self.check_assignment(sources)
            expected = next(
                n
                for n in range(len(names) + 1)
                if any(
                    all(set(team) & set(runs) for runs in sources.values())
                    for team in itertools.combinations(names, n)
                )
            )
            self.assertTrue(actual["minimum_cardinality"])
            self.assertEqual(len(actual["by_run"]), expected)

    def test_cut_frontier_returns_sufficient_group_without_minimum_claim(self):
        # Six disjoint triangles. Each triangle has three choices of two runs.
        sources = {
            str((i, j)): [str(i * 3 + j), str(i * 3 + (j + 1) % 3)]
            for i in range(6)
            for j in range(3)
        }
        self.assertFalse(self.check_assignment(sources)["minimum_cardinality"])

    def test_base_only_and_missing_sources_differ(self):
        self.assertEqual(contributors({}), {"by_run": {}, "minimum_cardinality": True})
        with self.assertRaisesRegex(ValueError, "missing edit source"):
            contributors({"4": []})
