"""Audit the released pytest observations without importing archived code."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path

from bench.independent_pool_pytest import startup_failure
from bench.independent_pool_verify import accounting, check_cover, load, sha, verified, verify

RESULTS = Path(__file__).resolve().parents[1] / "bench" / "results"
COSTS = RESULTS / "independent-pool-costs.json.gz"
PUBLIC, GRADE, ATTRIBUTION, STRESS = (
    RESULTS / f"independent-pool-{name}.json.gz"
    for name in ("public", "grade", "attribution", "stress")
)


def pytest_sessionstart():
    raise AttributeError("fixture")


class IndependentGrade(unittest.TestCase):
    def test_module_startup_is_not_a_blanket_error_exemption(self):
        here = Path(__file__).resolve()
        self.assertIsNone(startup_failure(AttributeError(), here))
        try:
            pytest_sessionstart()
        except AttributeError as error:
            self.assertGreater(startup_failure(error, here), 0)
            self.assertIsNone(startup_failure(error, here.with_name("other.py")))
        try:
            raise AttributeError("fixture")
        except AttributeError as error:
            self.assertIsNone(startup_failure(error, here))

    def test_frozen_study(self):
        self.assertEqual(
            sha(PUBLIC.read_bytes()),
            "da7d3ffd1520b6fc3db2d6e8a6dbbffb5d14acab8d666a88b882e5c0176a1b15",
        )
        scores = verified(PUBLIC, GRADE, ATTRIBUTION, STRESS)
        display, log = scores["7205"], scores["7571"]
        self.assertEqual(sum(m["status"] == "recovered" for m in display.values()), 11)
        self.assertEqual(sum(m["status"] == "recovered" for m in log.values()), 4)
        self.assertEqual(display["adaptive"]["raw_contributors"], 2)
        self.assertEqual(display["whole"]["matches"], 7)
        self.assertEqual(display["adaptive"]["display_matches"], 30)
        self.assertEqual(display["local-style"]["display_matches"], 64)
        self.assertEqual(display["peer-style"]["display_matches"], 64)
        self.assertEqual(log["local"]["supplement"], 32)
        self.assertEqual(log["adaptive"]["status"], "miss")
        self.assertEqual(log["adaptive"]["proposals"], 8)
        self.assertNotIn("raw_contributors", log["peer"])
        self.assertTrue(all(not x for x in load(STRESS)["cases"]["7571"]["head"]["tests"]))

    def test_public_roster_proposals_and_cost_are_checked(self):
        for problem in ("repeated", "roster", "time"):
            data = load(PUBLIC)
            case = data["cases"]["7205"]
            plan = case["decisions"]["adaptive"]
            if problem == "repeated":
                plan["trials"].insert(0, plan["trials"][0])
            elif problem == "roster":
                next(iter(case["pool"].values()))["patch"] = "0" * 64
            else:
                plan["planning"]["cpu"] = float("nan")
            with self.subTest(problem), self.assertRaises(ValueError):
                verify(data)

    def test_grade_binds_test_set_inputs_and_both_replays(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grade.gz"
            for problem in ("input", "coverage", "module", "patch", "verdict", "startup"):
                data = load(GRADE)
                case = data["cases"]["7205"]
                _, second = next(iter(case["nominations"].values()))
                if problem == "input":
                    case["originals"].popitem()
                elif problem == "coverage":
                    case["control"]["names"].pop()
                elif problem == "module":
                    data["tests"]["7205"][1] = "0" * 64
                elif problem == "patch":
                    second["patch"] = "0" * 64
                elif problem == "verdict":
                    second["passed"] = False
                else:
                    second.update(startup="AttributeError", line=4, passed=False)
                path.write_bytes(gzip.compress(json.dumps(data).encode()))
                with self.subTest(problem), self.assertRaises(ValueError):
                    verified(PUBLIC, path)

    def test_costs_include_failure_and_uncached_cli_reproduction(self):
        records = (PUBLIC, GRADE, ATTRIBUTION, STRESS)
        self.assertEqual(accounting(*records, load(COSTS)), {"wall": 4399.16, "cpu": 243.33})
        charges = load(COSTS)
        del charges["commands"]["interrupted"]
        with self.assertRaisesRegex(ValueError, "missing process"):
            accounting(*records, charges)
        charges = load(COSTS)
        charges["cli"]["adaptive"]["cost"]["cache_hits"] = 1
        with self.assertRaisesRegex(ValueError, "CLI cost"):
            accounting(*records, charges)

    def test_spurious_second_contributor_is_detected(self):
        origins = {"1": ["a", "b"], "2": ["b"]}
        cover = {"by_run": {"a": ["1"], "b": ["2"]}, "minimum_cardinality": True}
        with self.assertRaisesRegex(ValueError, "shorter cover"):
            check_cover({"origins": origins, "cover": cover}, {"a", "b"})
