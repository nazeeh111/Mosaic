"""Raw program data is unnecessary for the published ambiguity audit."""

from __future__ import annotations

import gzip
import json
import unittest
from copy import deepcopy

from bench import verify_algorithm_grade as study


class AlgorithmGrade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = (study.HERE / "algorithms.json").read_bytes()
        cls.grade = json.loads(
            gzip.decompress((study.HERE / "algorithm-grade.json.gz").read_bytes())
        )

    def test_three_panels_and_full_cost(self):
        result = study.read()
        for key, n, wins in [
            ("eligible", 29, [9, 9, 8, 12]),
            ("shared", 22, [9, 9, 8, 11]),
            ("complete", 15, [7, 7, 6, 8]),
        ]:
            rows = result["panels"][key]
            self.assertEqual({rows[m]["cases"] for m in study.ARMS}, {n})
            self.assertEqual([rows[m]["supported"] for m in study.ARMS], wins)
        self.assertEqual(result["original"]["unknown"], 59)
        self.assertEqual(result["command_seconds"], {"cpu": 119.73, "wall": 1526.55})

    def test_omitted_failed_attempt_or_changed_question(self):
        for attack in ("omit", "decision", "replay", "native", "budget", "drop"):
            with self.subTest(attack=attack), self.assertRaises(ValueError):
                data = deepcopy(self.grade)
                item = next(r for r in data["rows"] if r.get("state") == "difference")
                proposed = item["arms"]["mosaic"]
                if attack == "omit":
                    del data["commands"]["original"]
                elif attack == "decision":
                    item["decision"] = "0" * 64
                elif attack == "replay":
                    proposed["repeated"][0] = proposed["choices"][1]
                elif attack == "native":
                    item["native"]["passes"][0] = -1
                elif attack == "drop":
                    data["rows"].pop()
                else:
                    proposed["queries"] = 129
                study.verify(self.first, data)

    def test_input_bytes_remain_bound(self):
        with self.assertRaisesRegex(ValueError, "first decision seal"):
            study.verify(self.first + b" ", self.grade)

    def test_later_search_is_bound_to_the_same_population(self):
        later = json.loads(gzip.decompress((study.HERE / "development.json.gz").read_bytes()))
        counts = study.development(self.grade, later)
        self.assertEqual((counts["cases"], counts["questions"], counts["supported"]), (29, 24, 21))
        self.assertEqual((counts["shared"], counts["shared_supported"]), (22, 20))
        later["rows"].reverse()
        with self.assertRaisesRegex(ValueError, "mismatched replay"):
            study.development(self.grade, later)
