import unittest

from bench.verify_refinement import OUTPUT, check, read_gz


class RefinementRecords(unittest.TestCase):
    def test_all_four_runs_including_abstentions(self):
        data = read_gz(OUTPUT)
        costs = check(data)
        self.assertEqual(
            {key: row[0] for key, row in costs.items()},
            {
                ("earlier", "fresh"): 39,
                ("joined", "fresh"): 39,
                ("earlier", "reuse"): 27,
                ("joined", "reuse"): 6,
            },
        )
        joined = data["versions"]["joined"]["runs"]["reuse"]
        self.assertEqual(joined["residual"]["missing"], ["gate/bound"])
        self.assertEqual(joined["reproduction"]["result"]["contrast"]["upper"], 2)
        self.assertEqual(sum(r["unknown"] == 63 for r in joined["trace"]), 2)

    def test_no_relabeling_or_unpaid_rejections(self):
        for kind in ("invented", "lost", "conflict", "accounting", "replay"):
            data = read_gz(OUTPUT)
            joined = data["versions"]["joined"]
            result = joined["runs"]["reuse"]
            if kind == "invented":
                row = next(r for r in result["trace"] if r["unknown"] == 63)
                row["checks"]["dispatch"] = False
                row["unknown"] ^= 2
            elif kind == "lost":
                joined["certificate"]["result"]["refinement"]["blocked"].pop()
            elif kind == "conflict":
                result["residual"]["incompatible"] = ["gate/bound"]
            elif kind == "accounting":
                result["cost"]["test_processes"] -= 1
            else:
                result["reproduction"]["result"]["checks"]["gate/bound"] = True
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                check(data)
