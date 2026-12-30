"""Check attribution, failures, costs and negative controls without any third-party code."""

import unittest
from copy import deepcopy

from bench.receiver_rules import child_rules, distribute, redirects
from bench.verify_fresh import read_gz
from bench.verify_receiver_grade import GRADES, verify
from bench.verify_receivers import PUBLIC
from bench.verify_receivers import verify as public


class ReceiverEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.search = read_gz(PUBLIC)
        cls.grades = read_gz(GRADES)

    def test_controls_and_unavailable_programs(self):
        decisions = public(self.search)
        self.assertEqual({k: r["unique"] for k, r in decisions.items()}, {"12489": 88, "14034": 78})
        grade = verify(self.search, self.grades)
        self.assertEqual(grade["12489"]["originals"], {"failed": 12, "unavailable": 3})
        self.assertEqual(grade["14034"]["originals"], {"failed": 17})
        for c in decisions:
            self.assertEqual(decisions[c]["passes"], grade[c]["confirmed"])
            methods = decisions[c]["methods"]
            self.assertEqual(methods["rule-pool"]["passing"], methods["rule-base"]["passing"])
            self.assertEqual(methods["rule-single"]["passing"], [grade[c]["primary"]])
            self.assertTrue(
                all(not v["passing"] for k, v in methods.items() if not k.startswith("rule-"))
            )

    def test_weakened_grades_and_missing_repeats(self):
        rows = self.grades["14034"]["records"]
        key = next(k for k in rows if k.endswith("-1"))
        for damage in ("omit", "execution", "panel", "timing", "patch"):
            bad = deepcopy(self.grades)
            row = bad["14034"]["records"][key]
            if damage == "omit":
                del bad["14034"]["records"][key]
            elif damage == "execution":
                row["upstream"]["result"]["executed"] -= 1
            elif damage == "panel":
                row["panel"]["result"]["tests"]["mixed"] = False
            elif damage == "patch":
                row["patch"] = "0" * 64
            else:
                row["charge"]["seconds"] = 0
            with self.subTest(damage=damage), self.assertRaises(ValueError):
                verify(self.search, bad)

    def test_cost_and_roster_integrity(self):
        bad = deepcopy(self.search)
        bad["12489"]["controls"]["whole"]["trace"].pop()
        with self.assertRaisesRegex(ValueError, "budget"):
            public(bad)
        bad = deepcopy(self.search)
        bad["14034"]["measurements"][bad["14034"]["pool"]["base"]]["checks"]["mixed"] = True
        with self.assertRaisesRegex(ValueError, "initial"):
            public(bad)

    def test_other_identifiers_and_syntactic_limits(self):
        src = """class Vector:
    @staticmethod
    def allocate(v):
        return Item.__new__(V, v)
    def flip(owner):
        return build(4)
V = Vector
build = V.allocate
"""
        (result,) = redirects(src)
        self.assertIn("Item.__new__(cls, v)", result[0])
        self.assertIn("type(owner).allocate(4)", result[0])
        self.assertFalse(list(redirects(src.replace("@staticmethod", "@unknown"))))
        rule = "for part in obj.parts:\n    if obj.uniform: pass\n    elif part.chosen: pass\n"
        (entry,) = child_rules(rule)
        self.assertEqual(entry, ("uniform", "parts", "chosen"))
        target = "if x.y.chosen and view.allowed():\n    props['chosen'] = True\n"
        self.assertFalse(list(distribute(target, entry, {"props"})))
        (change,) = distribute(target, entry, {"props", "views"})
        self.assertIn("part.allowed()", change[0])
