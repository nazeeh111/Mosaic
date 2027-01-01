"""Checks that need neither candidate code nor outcomes to run."""

from __future__ import annotations

import itertools
import unittest
from collections import Counter
from copy import deepcopy

from bench.evidence import sha
from bench.variance import budget, grade, incidence, inputs, select, verify


def patch(line, file="lib/module.js"):
    return f"diff --git a/{file} b/{file}\n--- a/{file}\n+++ b/{file}\n@@ -1 +1 @@\n{line}\n"


def group(key, issue, *patches):
    return {
        "id": key,
        "instance_id": issue,
        "candidates": [{"patch": p, "runs": [i], "ok_mean": i % 2} for i, p in enumerate(patches)],
        "issue": "Confidential",
        "group_ok_mean": 0.5,
    }


class BlindOrders(unittest.TestCase):
    def test_anonymous_order_has_no_label_or_source_order_dependency(self):
        x, y, z = patch("+x = 0"), patch("+y = 1"), patch("+z = 3")
        raw = [group("a", "task", x, y, z), group("b", "task", z), group("c", "other", y)]
        batch = inputs.blind(raw)
        for q in raw:
            for c in q["candidates"]:
                c["ok_mean"] = 1 - c["ok_mean"]
                c["runs"] = []
            q["candidates"].reverse()
        self.assertEqual(batch, inputs.blind(raw[::-1]))
        orders = select.nominate(batch)
        a = orders[sha("a")]
        self.assertEqual(a["patches"][a["orders"]["peer"][0]], sha(z.encode()))
        self.assertEqual(a["patches"][a["orders"]["unrelated"][0]], sha(y.encode()))
        self.assertNotIn("Confidential", str(orders))
        self.assertNotIn("module.js", str(orders))
        matrix = incidence.reconstruct(batch, {"input": sha(batch), "rows": orders})
        incidence.check(orders, matrix)
        bad = deepcopy(orders)
        bad[sha("a")]["orders"]["peer"].reverse()
        with self.assertRaisesRegex(ValueError, "rank"):
            incidence.check(bad, matrix)
        matrix[sha("task")][0][1] += 1
        with self.assertRaisesRegex(ValueError, "counts"):
            incidence.check(orders, matrix)
        batch[0]["grade"] = True
        with self.assertRaisesRegex(ValueError, "unexpected"):
            select.nominate(batch)

    def test_ignore_context_docs_repeats_and_short_lines_keep_path_and_direction(self):
        p = patch("+x = 7") + patch("+x = 7") + patch("-a b") + patch(" x = 9")
        for path in (
            "docs/a.py",
            "src/foo_test.go",
            "app/__tests__/c.ts",
            "x/y.snap",
            "ATest.java",
        ):
            p += patch("+x = 9", path)
        self.assertEqual(select.changes(p)[0], {("lib/module.js", "+", "x", "=", "7")})
        self.assertEqual(select.changes(p)[0], set(incidence.atoms(p)))
        self.assertFalse(select.changes(p)[0] & select.changes(patch("-x = 7"))[0])
        self.assertFalse(select.changes(p)[0] & select.changes(patch("+x = 7", "src/y.js"))[0])

    def test_duplicating_one_peer_is_not_an_extra_vote(self):
        a, b = {"x", "y"}, {"z"}
        self.assertEqual(select.primary([b, a], [a, b, b, b]), ([1, 0], [1, 2], [0, 0]))
        self.assertEqual(select.primary([b, a, a], [])[0], [1, 2, 0])

    def test_original_decisions_reconstructed_from_incidence_only(self):
        for panel, total, tasks, deltas in zip(
            incidence.FROZEN, (1156, 1189), (82, 91), (125, 126), strict=True
        ):
            rows, matrix, outcomes = verify.load(panel)
            self.assertEqual(len(verify.timing(panel, rows, tasks)), 2)
            observed = {k: verify.outcomes(q, outcomes["rows"][k]) for k, q in rows.items()}
            self.assertTrue(all(any(o) for o in observed.values()))
            result = {
                k: verify.values(q, outcomes["rows"][k], observed[k]) for k, q in rows.items()
            }
            self.assertEqual(sum(r["peer"] for r in result.values()), 177 if tasks == 82 else 133)
            self.assertEqual(
                sum(r["gpt_both"] for r in result.values()), 172.5 if tasks == 82 else 174.5
            )
            self.assertEqual((len(rows), len(matrix)), (240, tasks))
            self.assertEqual(sum(len(a["patches"]) for a in rows.values()), total)
            self.assertEqual(
                sum(a["orders"]["own"][0] != a["orders"]["peer"][0] for a in rows.values()), deltas
            )


class ArchivedGrades(unittest.TestCase):
    def test_reversed_labels_and_out_of_range(self):
        order = [2, 0, 1]
        self.assertEqual(grade.convert_pick("A", order, True), 1)
        self.assertEqual(grade.convert_pick("A", order, False), 2)
        self.assertEqual(grade.convert_pick("B", order, True), 0)
        for pick in ("", "D", "AB", None):
            self.assertIsNone(grade.convert_pick(pick, order, True))
        self.assertEqual(
            verify.costs([None, 0, None, 1.25]), {"total_known": 1.25, "measured": 2, "missing": 2}
        )
        with self.assertRaisesRegex(ValueError, "invalid"):
            grade.amount("nan")

    def test_empty_attempts_and_contradictions_cannot_inflate_the_score(self):
        group = {"patches": [1, 2]}
        runs = [[0, 1], [0, 1], [1, 0], [1, 0], [None, 0]]
        self.assertEqual(verify.outcomes(group, {"runs": runs}), [1, 0])
        runs[4][1] = 1
        with self.assertRaisesRegex(ValueError, "unrepresented"):
            verify.outcomes(group, {"runs": runs})
        runs[4] = [0, 0]
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            verify.outcomes(group, {"runs": runs})

    def test_three_plus_two_against_literal_subsets(self):
        # Duplicates consume budget. A missing attempt cannot corroborate a patch.
        proposals = [{"a", "b", "c"}, {"x", "z"}, {"a", "b"}, {"c", "z"}, {"x"}]
        keys = [("a", 0), ("b", 0), ("c", 1), ("d", 1), ("e", 1)]
        good = [0, 1, 1, 0, 0]
        labels = [[0, 0, 1, 1, None], [2, 3, 3, 4, None]]
        occ = Counter(
            sum(1 << i for i, s in enumerate(proposals) if t in s) for t in set.union(*proposals)
        )
        runs = {
            "a": {"runs": [[i] for i in labels[0]]},
            "b": {"runs": [[i - 2 if i is not None else None] for i in labels[1]]},
        }
        values = budget.pair(
            list(occ.items()), {"a": range(2), "b": range(2, 5)}, runs, good, keys, "a", "b"
        )

        def reference(a, b):
            left, right = set(a) - {None}, set(b) - {None}
            ranks = []
            for mine, peers in ((left, right), (right, left)):
                for i in mine:
                    shared = len(proposals[i] & set().union(*(proposals[j] for j in peers)))
                    own = sum(len(proposals[i] & proposals[j]) for j in mine - {i})
                    ranks.append((-shared, -own, keys[i], i))
            return good[min(ranks)[-1]]

        mixtures = [
            reference(a, b)
            for k in (2, 3)
            for a in itertools.combinations(labels[0], k)
            for b in itertools.combinations(labels[1], 5 - k)
        ]
        self.assertEqual(len(mixtures), 200)
        self.assertAlmostEqual(values[4], sum(mixtures) / len(mixtures))
        self.assertEqual(values[0], (reference(labels[0], []) + reference([], labels[1])) / 2)
