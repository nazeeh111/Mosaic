"""A single red test can hide a sequence of independent failures."""

import itertools
import json
import unittest

from test_engine import Project

from mosaic.audit import audit
from mosaic.control import reproduce, resume_point
from mosaic.diagnosis import after_handoff
from mosaic.edits import Space
from mosaic.engine import recover
from mosaic.execution import discover
from mosaic.trace_map import experiments
from mosaic.workspace import digest, git


def pipeline(n):
    base = {"service.py": "".join(f"def step{i}():\n    return 0\n\n" for i in range(n))}
    return Space(base, [{"service.py": base["service.py"].replace("return 0", "return 1")}])


class Sequences(unittest.TestCase):
    def test_every_order_and_every_required_setting_through_five_stages(self):
        count = 0
        for n in range(2, 6):
            s = pipeline(n)
            self.assertEqual(n, len(s.items))
            for case in itertools.product(itertools.permutations(range(n)), range(1, s.full)):
                order, answer = case
                rows = {0: 0, s.full: 0}
                seen = set(rows)
                profiles = []

                def visit(mask, answer=answer, order=order, profiles=profiles):
                    profiles.append(mask)
                    hits = {}
                    for i in order:
                        hits[2 + 3 * i] = 1
                        if (mask ^ answer) & (1 << i):
                            break
                    return {"service.py": hits}

                for mask, why in experiments(
                    s, rows, {}, seen, 1, visit, names=["pipeline"], progress={}
                ):
                    self.assertNotIn(mask, seen)
                    self.assertEqual(why["arm"], "follow")
                    seen.add(mask)
                    rows[mask] = int(mask == answer)
                    if rows[mask]:
                        break
                self.assertIn(answer, rows, case)
                self.assertLessEqual(len(rows) - 2, n)
                self.assertLessEqual(len(profiles), n)
                count += 1
        self.assertEqual(count, 4 + 36 + 336 + 3600)

    def test_inherited_credit_and_incomplete_attribution(self):
        sources = {"1": ["a", "resume"], "2": ["b", "resume"], "4": ["resume"]}
        inherited = after_handoff(sources, {"resume": "prior"}, {"prior": 3})
        self.assertEqual(inherited["inherited"], {"resume": ["1", "2"]})
        self.assertEqual(inherited["cover"]["by_run"], {"a": ["1"], "b": ["2"], "resume": ["4"]})
        unknown = after_handoff(sources, {"resume": "prior"}, {})
        self.assertIsNone(unknown["cover"])
        self.assertEqual(unknown["unlocated_starts"], ["resume"])
        missing = after_handoff(sources, {"resume": "prior"}, {"prior": 7})
        self.assertEqual(missing["unattributed"], ["4"])
        self.assertIsNone(missing["cover"])

    def test_incomparable_traces_and_changed_guards_stop_local_advice(self):
        s = pipeline(4)
        for other in ({2: 1, 8: 1}, {2: 1, 5: 1}, {}):
            rows = {0: 2, s.full: 2}
            seen = set(rows)

            def observe(mask, other=other):
                return {"service.py": {2: 1, 5: 1} if not mask else other}

            progress = {}
            for trial, _ in experiments(
                s, rows, {}, seen, 3, observe, names=["bad", "good"], progress=progress
            ):
                rows[trial] = 2
                seen.add(trial)
            self.assertEqual(progress, {})
            self.assertEqual(len(seen), 3)


class LiveSequence(Project):
    def service(self, *, missing=False):
        code = pipeline(8).base["service.py"]
        (self.repo / "service.py").write_text(code)
        tests = self.repo / "tests"
        tests.mkdir()
        wanted = (1, 0, 1, 1, 0, 1, 0, 1)
        checks = "".join(
            f"        self.assertEqual(service.step{i}(),{value})\n"
            for i, value in enumerate(wanted)
        )
        if missing:
            checks += "        self.assertTrue(hasattr(service,'finish'))\n"
        (tests / "test_path.py").write_text(
            "import service, unittest\nclass Checks(unittest.TestCase):\n    def test_path(self):\n"
            + checks
            + "    def test_guard(self):\n        self.assertTrue(callable(service.step0))\n"
        )
        git(self.repo, "add", "--", "service.py", "tests")
        git(
            self.repo,
            "-c",
            "user.name=Demo",
            "-c",
            "user.email=demo@example.org",
            "commit",
            "-qm",
            "first unmet step",
        )
        spec = discover(
            self.repo,
            "HEAD",
            ["service.py"],
            "restore the data processing stages",
            "tests",
            None,
            180,
        )
        log = self.create(self.root / "path", spec)

        def version(indices):
            text = code
            for i in indices:
                first = f"def step{i}():\n    return "
                text = text.replace(first + "0", first + "1")
            return {"service.py": text}

        log.record("even", "final", version((0, 2, 4, 6)))
        log.record("odd", "final", version((1, 3, 5, 7)))
        return log, version

    def test_transfer_and_resume_from_the_furthest_observed_path(self):
        log, version = self.service()
        first, out = recover(log, budget=3, coverage=True, reuse=True, reduce=False)
        self.assertEqual(first["status"], "budget")
        card = out / "next.json"
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])
        task = json.loads(card.read_bytes())
        self.assertEqual(len(task["missing"]), 1)
        self.assertTrue(task["core_minimum_cardinality"])
        self.assertEqual(task["progress"]["check"], task["missing"][0])
        self.assertEqual(task["progress"]["base_edits_reached"], 1)
        self.assertEqual(task["progress"]["witness_edits_reached"], 4)
        self.assertEqual(task["tree"], digest(version((0, 2))))
        self.assertEqual(reproduce(log, card)["progress"], task["progress"])
        tree, resume = resume_point(log, card)
        self.assertEqual(tree, version((0, 2)))
        self.assertEqual(resume["progress"], task["progress"])
        r, answer = recover(log, budget=5, coverage=True, reuse=True, reduce=False)
        self.assertEqual(r["winner"], 173)
        self.assertTrue(r["new_over_failed_pool"] and r["cross_run_required"])
        self.assertEqual(r["tree"], digest(version((0, 2, 3, 5, 7))))
        self.assertEqual(r["cost"]["test_processes"], 7)
        self.assertTrue(audit(log, answer / "report.json")["decision_replay"])
        with self.assertRaisesRegex(ValueError, "superseded"):
            resume_point(log, card)

    def test_entering_a_later_stage_is_not_a_pass(self):
        log, _ = self.service(missing=True)
        r, out = recover(log, budget=8, coverage=True, reduce=False)
        self.assertIsNone(r["winner"])
        self.assertIn("progress", r["residual"])
        self.assertTrue((out / "next.json").exists())
        self.assertFalse((out / "solution.patch").exists())
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])
