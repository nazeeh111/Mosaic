"""Checks that need neither candidate code nor outcomes to run."""

from __future__ import annotations

import unittest
from copy import deepcopy

from bench.evidence import sha
from bench.variance import incidence, inputs, select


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
            rows, matrix = incidence.frozen(panel)
            self.assertEqual((len(rows), len(matrix)), (240, tasks))
            self.assertEqual(sum(len(a["patches"]) for a in rows.values()), total)
            self.assertEqual(
                sum(a["orders"]["own"][0] != a["orders"]["peer"][0] for a in rows.values()), deltas
            )
