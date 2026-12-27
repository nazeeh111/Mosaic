import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

from bench.partition import Profile, _plan, proposals, regions


def load(folder, source):
    path = (Path(folder) / "logic.py").resolve()
    path.write_text(source["logic.py"])
    return runpy.run_path(str(path))


class PartitionTests(unittest.TestCase):
    def test_recover_without_a_literal_test_input(self):
        old = {"logic.py": "def run(x):\n    return x.strip()\n"}
        new = {"logic.py": "def run(x):\n    return ''\n"}
        sites = regions(old, new)
        self.assertEqual(len(sites), 1)
        with tempfile.TemporaryDirectory() as tmp:
            previous = sys.gettrace()
            a = Profile(tmp, sites, "left")
            b = Profile(tmp, sites, "right")
            original = load(tmp, old)
            changed = load(tmp, new)
            with a.test("preserve"):
                self.assertEqual(original["run"](" special value "), "special value")
            with b.test("fix"):
                self.assertEqual(changed["run"](None), "")
            self.assertIs(sys.gettrace(), previous)
            self.assertNotIn("special value", json.dumps(a.data))
            candidates = list(proposals(old, new, sites, a.data, b.data, ["preserve"], ["fix"]))
            self.assertGreaterEqual(len(candidates), 1)
            repaired = load(tmp, candidates[0][0])["run"]
            self.assertEqual(repaired("  unseen  "), "unseen")
            self.assertEqual(repaired(None), "")
            self.assertNotIn("special value", candidates[0][0]["logic.py"])

    def test_no_decision_from_identical_evidence(self):
        self.assertEqual(list(_plan([{"flag": 2}], [{"flag": 2}])), [])
        self.assertEqual(list(_plan([{"flag": 3}], [{"flag": 3}])), [])
        self.assertEqual(list(_plan([{"flag": 1}], [{"flag": 3}])), [("flag", 1, 1)])

    def test_unrelated_same_method_name_and_unsafe_attribute_are_ignored(self):
        template = """class Foreign:
    def choose(self, value):
        return value

class Local:
    @property
    def attribute(self):
        raise AssertionError('unexpected descriptor access')

    def choose(self, value):
        result = value
        if False:
            result = self.attribute
        return result
"""
        old = {"logic.py": template}
        new = {"logic.py": template.replace("result = value", "result = None")}
        sites = regions(old, new)
        with tempfile.TemporaryDirectory() as tmp:
            a = Profile(tmp, sites, "left")
            code = load(tmp, old)
            with a.test("other"):
                code["Foreign"]().choose(1)
            self.assertFalse(a.data)
            with a.test("local"):
                code["Local"]().choose(1)
            self.assertTrue(a.data)
            self.assertNotIn("self.attribute", json.dumps(a.data))
