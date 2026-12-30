"""Propose local experiments without trusting predicted answers."""

import itertools
import unittest

from test_engine import Project

from mosaic.audit import audit
from mosaic.edits import Space
from mosaic.engine import recover, solve
from mosaic.separation import _infer, separate
from mosaic.workspace import git


def fixture():
    base = {"a": None, "b": None, "c": "ready = 0\nextra = 0\n"}
    inputs = [{**base, k: "on"} for k in ("a", "b")]
    inputs.append({**base, "c": "ready = 1\nextra = 1\n"})
    return Space(base, inputs)


class Separation(unittest.TestCase):
    def test_recovers_without_mapping_or_a_passing_version_of_c(self):
        space = fixture()
        calls = []

        def measure(tree, role):
            calls.append((role, tree))
            ok = int(tree["a"] is not None) | (int(tree["b"] is not None) << 1)
            ok |= int(tree["c"] == "ready = 1\nextra = 0\n") << 2
            return {"passed": ok | 8 if ok == 7 else ok}

        result = solve(space, ["q", "x", "k", "j"], measure, budget=1, method="separate")
        self.assertEqual(result["status"], "recovered")
        self.assertEqual(len(calls), 5)
        self.assertEqual(calls[-1][0], "search")
        self.assertTrue(all(not (row["passed"] & 4) for row in result["trace"][:-1]))
        decision = result["trace"][-1]["decision"]
        self.assertEqual((decision["arm"], decision["inferred"]), ("separate", True))
        self.assertEqual(len(decision["probes"]), 1)
        self.assertFalse(result["exhaustive"])

    def test_joint_failure_always_beats_a_prediction(self):
        sp = fixture()

        def check(t, role):
            return {"passed": int(bool(t["a"])) + 2 * int(bool(t["b"]))}

        result = solve(sp, ["a", "b", "j"], check, budget=1, method="separate")
        self.assertIsNone(result["winner"])
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "separate")
        self.assertEqual(result["trace"][-1]["passed"], 3)
        self.assertEqual(result["residual"]["missing"], ["j"])

    def test_deferred_values_cannot_vote(self):
        sp = fixture()
        a, b, c = sp.originals
        data = {0: 0, a: 1, b: 2, c: 0}
        self.assertEqual(_infer(sp, 7, data, {}), {a: 1, b: 2})
        self.assertEqual(_infer(sp, 7, data, {a: 1}), {b: 2})
        self.assertIsNone(separate(sp, ["u", "v", "w"], data, {a: 1}, set(data)))
        self.assertIsNone(
            separate(sp, ["u", "v", "w"], data, {}, set(data), {"u": ["a", "b"], "v": ["a"]})
        )

    def test_all_three_variable_functions_on_complete_and_incomplete_tables(self):
        base = {k: None for k in "abc"}
        sp = Space(base, [{**base, k: "on"} for k in base])
        for f in range(256):
            for trial in ((0, 1, 2, 3, 4, 5, 6, 7), (0, 1, 2, 4), (0, 1, 6, 7)):
                rows = {m: (f >> m) & 1 for m in trial}
                pairs = list(itertools.combinations(trial, 2))
                expected = {
                    b: 1
                    for b in sp.originals
                    if any(x ^ y == b and rows[x] != rows[y] for x, y in pairs)
                    and all((x ^ y) & b or rows[x] == rows[y] for x, y in pairs)
                }
                self.assertEqual(_infer(sp, 1, rows, {}), expected)

    def test_rejects_a_rule_as_soon_as_it_disagrees_with_observation(self):
        sp = fixture()
        a, b, c = sp.originals
        rows = {0: 0, a: 1, b: 2, c: 0}
        self.assertEqual(_infer(sp, 7, rows, {}), {a: 1, b: 2})
        rows[a | b] = 2
        self.assertEqual(_infer(sp, 7, rows, {}), {b: 2})

    def test_bound_and_requirements(self):
        sp = fixture()
        a, b, c = sp.originals
        rows = {0: 0, a: 1, b: 2, c: 0}
        sp.needs.append((b, c ^ (c & -c)))
        self.assertIsNone(separate(sp, ["l", "r", "j"], rows, {}, set(rows)))
        result = solve(sp, ["l", "r", "j"], lambda t, r: {"passed": 0}, budget=0, method="separate")
        self.assertEqual(result["attempts"], 0)


class RealLedger(Project):
    def test_full_candidates_and_repeat_confirmations_with_inferred_groups(self):
        spec = {
            "version": 1,
            "goal": "Keep two independent changes and repair one hidden value",
            "paths": ["a", "b", "c"],
            "probe": {"argv": ["{python}", "test-actual.py"], "names": ["p", "q", "r", "all"]},
        }
        checker = """import json
from pathlib import Path as P
p=P('a').exists()
q=P('b').exists()
r=P('c').read_text()=='ready = 1\\nextra = 0\\n'
print(json.dumps(dict(p=p,q=q,r=r,all=p and q and r)))
"""
        (self.repo / "test-actual.py").write_text(checker)
        (self.repo / "c").write_text(fixture().base["c"])
        git(self.repo, "add", "c", "test-actual.py")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "integrated",
        )
        log = self.create(self.root / "real", spec)
        sp = fixture()
        for i, m in enumerate(sp.originals):
            log.record(str(i), "attempt", sp.render(m))
        report, directory = recover(log, method="separate", budget=1, reuse=True)
        self.assertEqual(report["status"], "recovered")
        self.assertEqual(report["method"], "separate")
        self.assertTrue(report["trace"][-1]["decision"]["inferred"])
        self.assertEqual(len(report["confirmations"]), 2)
        self.assertTrue(audit(log, directory / "report.json")["consistent"])
        self.assertEqual((self.repo / "c").read_text(), sp.base["c"])
        self.assertFalse((self.repo / "a").exists())
        self.assertNotIn("scope_certificate", report)


class PooledExperiments(unittest.TestCase):
    def test_both_answers_halve_an_ambiguous_set(self):
        from mosaic.separation import _views, locate

        base = {str(i): None for i in range(6)}
        space = Space(base, [{**base, key: "changed"} for key in base])
        rows = {0: 0, space.full: 1}
        for cause in space.originals:
            table = rows.copy()
            for left in (6, 3, 2):
                guess, why = locate(space, ["q"], table, {}, set(table))
                self.assertEqual(why["alternatives"], left)
                self.assertEqual(why["positive_choices"], (left + 1) // 2)
                table[guess] = int(bool(guess & cause))
                if left == 3 and not table[guess]:
                    break
            eligible = [g for g in space.paths.values() if not _views(g, 1, table, {})[2]]
            self.assertEqual(eligible, [cause])

    def test_partial_and_cross_file_interactions(self):
        from mosaic.separation import locate

        space = fixture()
        a, b, _ = space.originals
        rows = {0: 0, a: 0, b: 0, a | b: 1}
        test = locate(space, ["interaction"], rows, {}, set(rows))
        self.assertTrue(test is None or "check" not in test[1])
        deferred = locate(space, ["interaction"], rows, {a | b: 1}, set(rows))
        self.assertTrue(deferred is None or "check" not in deferred[1])

    def test_search_never_accepts_on_inference(self):
        space = fixture()

        def impossible(tree, role):
            return {"passed": int(bool(tree["a"]) and not tree["b"])}

        r = solve(space, ["local", "missing"], impossible, method="separate", budget=12)
        self.assertIsNone(r["winner"])
        self.assertLessEqual(r["attempts"], 12)
        self.assertTrue(all(row["passed"] != 3 for row in r["trace"]))


class Resume(unittest.TestCase):
    def test_every_nonempty_prefix_costs_nothing_and_advances_the_same_schedule(self):
        a = "".join(f"x{i} = 0\n" for i in range(9))
        base = {"a": None, "b": None, "values": a}
        sp = Space(
            base,
            [{**base, "a": "ok"}, {**base, "b": "ok"}, {**base, "values": a.replace("= 0", "= 1")}],
        )
        goal = a.replace("x8 = 0", "x8 = 1")

        def run(prior, budget, version=3):
            def check(tree, role):
                mask = (
                    int(bool(tree["a"]))
                    | 2 * int(bool(tree["b"]))
                    | 4 * int(tree["values"] == goal)
                )
                return {"passed": mask, "cached": role == "search" and tree in prior}

            return solve(
                sp,
                ["first", "second", "third"],
                check,
                budget=budget,
                method="separate",
                separation_version=version,
            )

        def trace(result):
            return [(r["mask"], r["decision"]) for r in result["trace"] if r["role"] == "search"]

        reference = run([], 16)
        events = trace(reference)
        self.assertEqual(reference["status"], "recovered")
        self.assertGreater(len(events), 4)
        old_diverged = False
        for n in range(1, len(events)):
            with self.subTest(interruption=n):
                before = run([], n)
                self.assertEqual(trace(before), events[:n])
                cache = [sp.render(m) for m, _ in trace(before)]
                resumed = run(cache, len(events) - n)
                self.assertEqual(trace(resumed), events)
                self.assertEqual(resumed["attempts"], len(events) - n)
                self.assertEqual(resumed["winner"], reference["winner"])
                old_diverged |= trace(run(cache, len(events) - n, 2)) != events
        self.assertTrue(old_diverged)
