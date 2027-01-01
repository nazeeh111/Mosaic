"""Keep all blinded nominations, counterexamples, controls and timing charges."""

import contextlib
import io
import unittest
from copy import deepcopy

from bench.choice import landscape
from bench.choice.verify import GENERATED, GRADE, PUBLIC, SEALS, generation, read_gz, recount, sha


class ChoiceStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = read_gz(GENERATED)
        cls.search = read_gz(PUBLIC)
        cls.grade = read_gz(GRADE)
        cls.space = read_gz(landscape.OUT)

    def test_published_programs_and_null_model_control(self):
        for path, obj in [(GENERATED, self.inputs), (PUBLIC, self.search), (GRADE, self.grade)]:
            self.assertEqual(sha(obj), SEALS[path])
        self.assertEqual(sha(self.space), landscape.SEAL)
        result = recount(self.inputs, self.search, self.grade)
        self.assertEqual(result["choices"], {"A": 480})
        self.assertEqual(result["inference"]["tokens"], 85143)
        self.assertEqual(result["distinct"], 36)
        self.assertGreater(result["costs"]["record"]["wall"], result["inference"]["wall"])
        stats = result["scores"]
        self.assertEqual(stats["record"], stats["first"])
        self.assertEqual(
            [stats[k]["recovered"] for k in ("select", "record", "tips", "pass", "distance")],
            [0, 25, 1, 11, 25],
        )
        self.assertEqual(stats["record"]["multi"], 17)
        self.assertEqual(stats["record"]["exact"], 25)
        self.assertEqual(stats["sweep"]["solved"], 33)
        self.assertEqual(stats["sweep"]["originals"], 8)
        for row in self.search["rows"].values():
            a, b = (row["pools"][k] for k in ("model", "first"))
            self.assertEqual(a["runs"], b["runs"])
            self.assertEqual(a["arms"]["record"]["chain"], b["arms"]["record"]["chain"])
        with contextlib.redirect_stdout(io.StringIO()):
            total, details, _ = landscape.review(self.search, self.grade, self.space)
        self.assertEqual(total, {"programs": 11072, "wins": 40, "rejected": 0})
        self.assertEqual((details["model"]["reachable"], details["model"]["missing"]), (5, 9))
        self.assertEqual(details["sweep"]["reachable"], 7)

    def test_reject_unavailable_action_changed_worker_bad_grade_and_incomplete_space(self):
        inputs = deepcopy(self.inputs)
        next(iter(inputs["tasks"].values()))["rounds"][0]["changes"][0]["index"] = -1
        with self.assertRaisesRegex(ValueError, "off-menu"):
            generation(inputs)
        public = deepcopy(self.search)
        next(iter(public["rows"].values()))["pools"]["model"]["runs"][0].pop()
        with self.assertRaisesRegex(ValueError, "discarded"):
            recount(self.inputs, public)
        grade = deepcopy(self.grade)
        row = next(iter(grade["rows"].values()))
        next(t for t in row["tests"].values() if len(t["answers"]) == 2)["answers"].pop()
        with self.assertRaisesRegex(ValueError, "repeats"):
            recount(self.inputs, self.search, grade)
        space = deepcopy(self.space)
        next(iter(space["rows"].values()))["answers"].pop()
        with (
            self.assertRaisesRegex(ValueError, "incomplete"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            landscape.review(self.search, self.grade, space)
