"""Exercise the timing guardrails without installing Django or running archived code."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bench import fallback_timing as study
from bench import fallback_timing_worker as worker

PATH = "django/forms/boundfield.py"
SOURCE = """class BoundWidget:
    @property
    def id_for_label(self):
        return 1
"""


class BoundWidget:
    @property
    def id_for_label(self):
        return 1


class TimingTests(unittest.TestCase):
    def test_guard_binds_order_and_file_bytes(self):
        _, keys = study.public()
        for order in (keys, keys[::-1]):
            with self.assertRaisesRegex(ValueError, "unreviewed source"):
                worker.reviewed({key: {PATH: SOURCE} for key in order})
        with self.assertRaisesRegex(ValueError, "unreviewed panel"):
            worker.reviewed(dict.fromkeys(keys[:-1]))

    def test_only_replace_the_body(self):
        world = {
            worker.BASE: {PATH: SOURCE},
            "new": {PATH: SOURCE.replace("return 1", "return 2")},
            "signature": {PATH: SOURCE.replace("self", "self, extra")},
            "decorator": {PATH: SOURCE.replace("@property", "@staticmethod")},
            "other": {PATH: SOURCE + "side_effect = True\n"},
            "invalid": {PATH: SOURCE + "def broken("},
        }
        functions = {PATH: BoundWidget.id_for_label.fget}
        row = worker.replay(world, functions, lambda: BoundWidget().id_for_label)
        self.assertEqual(row, {worker.BASE: 1, "new": 2, "invalid": [0, ["syntax"]]})
        self.assertEqual(BoundWidget().id_for_label, 1)

    def test_restore_on_exception(self):
        fn = BoundWidget.id_for_label.fget
        old = fn.__code__
        _, new = worker.extract(PATH, SOURCE.replace("return 1", "raise LookupError"))
        with self.assertRaises(LookupError), worker.installed({fn: new}):
            _ = BoundWidget().id_for_label
        self.assertIs(fn.__code__, old)

    def test_bytecode_excludes_both_edited_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            modules = {}
            for name in [*worker.EDITABLE, "django/forms/forms.py"]:
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text("example = 1\n")
                modules["django." + path.stem] = SimpleNamespace(__file__=str(path))
            with patch.dict(sys.modules, modules), patch.object(sys, "pycache_prefix", None):
                worker.prime(root)
            self.assertEqual([p.name.split(".")[0] for p in root.rglob("*.pyc")], ["forms"])

    def test_published_timing_and_tampering(self):
        file = study.PUBLIC.with_name("fallback-timing.json.gz")
        data = study.read_gz(file)
        self.assertEqual(set(study.verify(data)), set(study.ARMS))
        for field, bad in (
            ("observations", {}),
            ("confirm", [[127, []]]),
            ("order", "other"),
            ("decisions", None),
            ("total", [0, 0]),
            ("times", {}),
            ("cached", -1),
            ("probe_processes", 0),
        ):
            row = data["runs"][0]
            original, row[field] = row[field], bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                study.verify(data)
            row[field] = original
