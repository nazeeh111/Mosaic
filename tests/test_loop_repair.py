"""Check only generated syntax and source-free evidence. No model program executes here."""

import ast
import unittest
from copy import deepcopy

from bench import verify_loops as study
from bench.loop_rules import recognize, render

SAMPLE = """def accumulate(size):
    xs = [6, 9]
    for j in range(2, size):
        if j % 3 == 1:
            xs.append(xs[j - 2] - xs[j + 4])
        else:
            xs.append(7 * j + 2)
    return xs
"""


class LoopChecks(unittest.TestCase):
    def test_alignment_and_a_nonbinary_period(self):
        host = recognize(SAMPLE.replace("xs", "values").replace("j", "step"))
        provider = recognize(SAMPLE.replace("2, size)", "2, size + 1)").replace("7 * j", "8 * j"))
        candidate = render(host, provider)
        ast.parse(candidate)
        self.assertIn("range(2, size + 1)", candidate)
        self.assertIn("values[step - 2] - (8 * (step + 4) + 2)", candidate)
        self.assertNotIn("xs[", candidate)

    def test_forward_read_must_have_a_closed_rule_for_every_remainder(self):
        for a, b in (
            ("j + 4", "j + 3"),
            ("== 1", "!= 1"),
            ("j - 2", "j - 3"),
            ("7 * j", "fn(j)"),
            ("range(2", "range(1"),
            ("xs[j + 4]", "xs[size + 4]"),
        ):
            with self.subTest(b=b):
                self.assertIsNone(recognize(SAMPLE.replace(a, b)))

    def test_archive_and_separate_grade(self):
        public, grade, extra = [study.read_gz(f) for f in (study.PUBLIC, study.GRADE, study.EXTRA)]
        results = study.verify(public, grade, extra)
        self.assertEqual(results["counts"]["solved"], 3)
        self.assertEqual(results["counts"]["fresh"], 925)
        self.assertEqual(results["methods"]["retime"]["accepted"], 0)
        self.assertEqual(results["methods"]["retime"]["numeric"], 1)
        record = dict(study.roster())["130"]
        row = public["rows"]["130"]
        self.assertEqual(row["plans"]["combine"]["winner"], row["plans"]["tune"]["winner"])
        for field in ("provider", "drop", "grade", "followup"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                work, g, x = deepcopy((row, grade["rows"]["130"], extra["rows"]["130"]))
                winning = work["plans"]["combine"]
                key = winning["winner"]
                if field == "provider":
                    winning["proposals"][0][0][2] = winning["proposals"][0][0][1]
                elif field == "drop":
                    del work["plans"]["splice"]
                elif field == "grade":
                    g["checks"][0][key][0] ^= 1
                else:
                    x["extra"]["results"][0][key] = 0
                study.assess(record, work, g, x)
