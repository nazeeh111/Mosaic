"""The pytest experiment may use only observed imports and explicit public inputs."""

import unittest

from bench.independent_pool_search import propose
from mosaic.workspace import digest

BASE = "def label(record):\n    return record.value\n"
USE = BASE.replace("record.value", "show(record.value)")
IMPORT = "from formats import show\n" + BASE
SUPPORT = {
    "src/formats.py": b"def show(x, digits=2): return x\n",
    "src/render.py": b"def render(val): return show(val, digits=5)\n",
}


def options(base, *versions, method="peer", support=SUPPORT):
    make = lambda text: {"src/label.py": text}
    pool = {digest(make(s)): make(s) for s in versions}
    return [(t["src/label.py"], why) for t, why in propose(make(base), pool, support, method)]


class ProjectOperations(unittest.TestCase):
    def test_wrapper_needs_a_separate_observed_provider(self):
        self.assertEqual(options(BASE, USE), [])
        self.assertEqual(options(BASE, IMPORT), [])
        self.assertEqual(options(BASE, USE, "from a import missing\n" + BASE), [])
        self.assertEqual(options(BASE, USE, "from a import show\n# different\n" + BASE), [])
        (result,) = options(BASE, USE, IMPORT)
        self.assertEqual(result[0], "from formats import show\n" + USE)
        self.assertNotEqual(result[1]["provider"], result[1]["consumer"])

    def test_offered_keyword_is_from_the_package_and_local_uses_one_input(self):
        chosen, plain = options(BASE, USE, IMPORT, method="peer-style")
        self.assertEqual(chosen[1]["keyword"], ["digits", 5])
        self.assertEqual(chosen[1]["usage"], 1)
        self.assertIn("show(record.value, digits=5)", chosen[0])
        self.assertIsNone(plain[1]["keyword"])
        self.assertEqual(options(BASE, USE, IMPORT, method="peer-style", support={}), [plain])
        chosen_local, _ = options(BASE, USE, method="local-style")
        self.assertEqual(chosen[0], chosen_local[0])
        self.assertIsNone(chosen_local[1]["provider"])

    def test_property_assignment_exclusion_preserves_a_real_setter(self):
        root = "class Item:\n    def __init__(self):\n        self.x = 1\n    @property\n    def value(self):\n        return self.x\n"
        bad = root.replace("self.x = 1", "self.x = 2\n        self.value = 4")
        setter = "    @value.setter\n    def value(self,v):\n        self.x = v\n"
        (repair,) = options(root, bad)
        self.assertEqual(repair[0], root.replace(" = 1", " = 2"))
        self.assertEqual(repair[1]["field"], "value")
        self.assertFalse(options(root, bad + setter))
        self.assertFalse(options(root + setter, bad + setter))
