"""Cross-repository ranking must be reproducible from unresolved public inputs."""

import json
import random
import tempfile
import unittest
from pathlib import Path

from bench.evidence import sha
from bench.learned_order import fit, keys, offsets, propose
from bench.learned_order_archive import replacements
from bench.learned_order_archive import summary as coverage
from bench.learned_order_check import PANEL, PUBLIC, choice, contributors, identify, tally
from bench.learned_order_field import contrasts
from bench.learned_order_inputs import PINS, examples
from bench.learned_order_report import published, report
from bench.learned_order_study import checkpoint, resume
from mosaic.edits import Space


def change(old, new):
    space = Space({"f.py": old}, [{"f.py": new}])
    (signature,) = keys(space)
    return signature


BEFORE = "def read(x,y):\n    return x - y\n"
AFTER = BEFORE.replace("-", "+")


def teacher(name, source, p, q):
    return {
        "name": name,
        "source": source,
        "rows": [[0, p], [1, q]],
        "keys": [change(BEFORE, AFTER)],
    }


class LearnTests(unittest.TestCase):
    def test_reversal_and_shape_on_different_code(self):
        forward = change(BEFORE, AFTER)
        backward = change(AFTER, BEFORE)
        self.assertEqual(forward, identify(BEFORE, AFTER))
        self.assertEqual(backward, identify(AFTER, BEFORE))
        self.assertEqual(forward[1], -backward[1])
        self.assertEqual(forward[2], backward[2])
        record = teacher("donor", "t", 1, 3)
        labels = fit([record], PUBLIC)
        new = "def total(subtotal, fees):\n    return subtotal - fees\n"
        other = change(new, new.replace("-", "+"))
        weights = offsets([other, backward, other], labels)
        self.assertGreater(weights[1], 0)
        self.assertEqual(weights[2], -weights[1])
        self.assertNotIn("subtotal", json.dumps(labels))
        rows = {0: 0, 1: 0, 2: 0, 4: 0}
        self.assertEqual(propose(rows, None, weights), 5)
        self.assertEqual(propose(rows, None, dict.fromkeys(weights, 0)), 3)

    def test_no_success_or_duplicate_vote(self):
        records = [
            teacher("k", "one", 0, 1),
            teacher("k", "one", 1, 0),
            teacher("k", "two", 0, 1),
            teacher("wrong", "three", PUBLIC, 0),
            teacher("wrong", "four", 0, PUBLIC),
        ]
        book = fit(records, PUBLIC)
        self.assertEqual(book, tally(records, "votes"))
        self.assertEqual(set(map(tuple, book.values())), {(1, 1)})
        records.append(teacher("other", "five", 2, 0))
        self.assertTrue(all(v == [0, 2] for v in fit(records, PUBLIC).values()))
        self.assertFalse(fit([teacher("a", "b", 1, 2)], PUBLIC))

    def test_reproduce_even_with_ties(self):
        rng = random.Random(42412)
        label = change(BEFORE, AFTER)
        learning = fit([teacher("z", "k", 0, 1)], PUBLIC)
        labels = [label] * 5
        prior = offsets(labels, learning)
        for _ in range(80):
            masks = rng.sample(range(32), rng.randint(1, 32))
            hints = {m: [rng.randint(0, 3) for _ in range(5)] for m in masks}
            rows = {m: sum(1 << i for i, x in enumerate(hints[m]) if not x) for m in masks}
            self.assertEqual(
                propose(rows, hints, prior), choice(rows, hints, labels, "votes", learning)
            )
            self.assertEqual(
                propose(rows, None, prior), choice(rows, {}, labels, "boolean-votes", learning)
            )

    def test_worker_history_and_changed_checkpoint(self):
        self.assertEqual(contributors([[1, 2, 0], [4, 0], [3, 0], [8]], 7), 2)
        self.assertEqual(contributors([[1, 0], [2, 0], [4, 0], [0]], 7), 3)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out"
            checkpoint(path, "a", {"votes": []})
            self.assertEqual(resume(path, "a"), [{"votes": []}])
            with self.assertRaises(ValueError):
                resume(path, "other")
            path.write_text(path.read_text().replace("[]", "[1]"))
            with self.assertRaises(ValueError):
                resume(path, "a")

    def test_full_panel_distinct_inputs_and_frozen_rich_prefix(self):
        for name in PINS:
            with self.subTest(name=name):
                public = examples(name)
                full = examples(name, grade=True)
                self.assertEqual(len(public), 48)
                self.assertEqual(full[:48], public)
                self.assertEqual(len(full), 112)
                self.assertEqual(len(set(full)), 112)
                if name == "rich":
                    self.assertEqual(
                        sha(full[:84]),
                        "273935bf9744b43c3d384152ef27ee42ad262c2c5212b7b753b11bf0e9e05691",
                    )

    def test_archived_substitution_requires_one_reversible_token(self):
        def changes(old, new):
            return list(replacements(f"--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-{old}\n+{new}\n"))

        before, after = "return x - y", "return x + y"
        self.assertEqual(changes(before, after), [change(before, after)])
        self.assertEqual(changes(before, "return y + x"), [])
        self.assertEqual(changes("# x - y", "# x + y"), [])
        self.assertEqual(changes("'x - y'", "'x + y'"), [])
        self.assertEqual(changes(before, "return x * y"), [])
        pools = {"task": {"a": (True, [0]), "b": (False, [1]), "c": (False, [])}}
        self.assertEqual(coverage(pools, True)["weighted_patches"], 0)
        self.assertEqual(coverage(pools, False)["matched_patches"], 2)
        self.assertEqual(coverage(pools, False)["weighted_patches"], 1)

    def test_published_panel_and_field_contrasts(self):
        public, grade, field = (published(part) for part in ("public", "grade", "field"))
        self.assertEqual(field["public"], sha(public))
        self.assertEqual(field["grade"], sha(grade))
        facts = report(public, grade)
        self.assertEqual((facts["training_sources"], facts["distinct_failed"]), (219, 162))
        self.assertEqual(facts["availability"]["missing_1"], 16)
        self.assertEqual(facts["availability"]["available_missed"], 46)
        totals = facts["methods"]
        for name, count in (("votes", 88), ("distance", 97), ("boolean-votes", 79)):
            self.assertEqual(totals[name]["new"], count)
            self.assertEqual(totals[name]["new"] + totals[name]["miss"], 191)
        self.assertEqual((totals["current"]["gain"], totals["current"]["loss"]), (10, 11))
        for (job, check), case in zip(contrasts(public, grade), field["cases"], strict=True):
            self.assertEqual((case["name"], case["seed"]), (job["name"], job["seed"]))
            values = case["results"]
            reference = values["reference"]
            masks = [m for m, _ in job["methods"]["select"]["trace"]]
            self.assertEqual(masks, case["inputs"])
            self.assertTrue(all(values[str(m)] != reference for m in masks))
            for method in ("votes", "current", "adaptive"):
                m = job["methods"][method]["answer"]
                if m is None:
                    m = check["methods"][method]["witness"][0]
                    self.assertEqual(case["decisions"][method], {"witness": m})
                    self.assertNotEqual(values[str(m)], reference)
                else:
                    self.assertEqual(case["decisions"][method], {"answer": m})
                    self.assertEqual(values[str(m)], reference)
        qr = field["cases"][1]["results"]
        self.assertEqual(qr["0"], {"passed": 29, "disagree": 528})
        self.assertEqual(qr["17"]["disagree"], 164)

    def test_disjoint_projects(self):
        refs = json.loads((Path(__file__).resolve().parents[1] / "bench/kernels.json").read_bytes())

        def projects(rows):
            return {"/".join(r["url"].split("/")[3:5]).lower() for r in rows.values()}

        self.assertEqual(tuple(PINS), PANEL)
        self.assertEqual(len(projects(PINS)), len(PANEL))
        self.assertFalse(projects(refs) & projects(PINS))
