"""A rejected answer should become a small, explicitly chosen regression contract."""

from __future__ import annotations

import io
import itertools
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from test_engine import SPEC, Project, tree

from mosaic.audit import audit
from mosaic.cli import main
from mosaic.control import certify, reproduce
from mosaic.engine import recover
from mosaic.extension import gate_names, rejection_cover
from mosaic.ledger import Ledger

COMMAND = ["{python}", "-c", "from code_under_test import f; raise SystemExit(int(f()[0] != 3))"]
GATE = {
    **{k: v for k, v in SPEC.items() if k != "probe"},
    "checks": {
        "alternate": COMMAND,
        "unrelated": ["{python}", "-c", "from code_under_test import f; assert f()[1] == 2"],
    },
}


def run_cli(*args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main([str(x) for x in args])
    return code, json.loads(buf.getvalue())


class Refine(Project):
    def prepare(self):
        self.log.record("one", "end", tree(1, 2))
        self.log.record("two", "end", tree(1))
        report, out = recover(self.log, budget=0)
        self.assertEqual(report["status"], "selected")
        return out / "report.json", self.root / "child"

    def test_cli_builds_separate_task_only_on_request(self):
        report, child = self.prepare()
        before = self.log.export()
        self.assertNotIn("refinement", certify(self.log, report, GATE))
        self.assertFalse(child.exists())
        file = self.root / "gate.json"
        file.write_text(json.dumps(GATE))
        code, receipt = run_cli(
            "--state", self.state, "certify", report, "--gate", file, "--refine-to", child
        )
        self.assertEqual((code, receipt["status"]), (1, "rejected"))
        update = receipt["refinement"]
        self.assertEqual(update["checks"], ["alternate"])
        self.assertTrue(update["minimum_cardinality"])
        self.assertEqual(update["blocked"], [receipt["confirmations"][0]["tree"]])
        self.assertEqual(self.log.export(), before)
        self.assertEqual(self.log.latest(), report.parent.name)
        with Ledger(child) as task:
            self.assertEqual(task.snapshots(), self.log.snapshots())
            self.assertEqual(task.ws.spec["checks"], {"alternate": COMMAND})
            result, folder = recover(task, budget=0, reuse=True)
            self.assertIsNone(result["winner"])
            self.assertEqual(result["residual"]["missing"], ["alternate"])
            self.assertEqual(reproduce(task, folder / "next.json")["missing"], ["alternate"])
        with self.assertRaisesRegex(ValueError, "new state"):
            certify(self.log, report, GATE, refine_to=child)

    def test_no_refinement_after_a_pass_or_unknown(self):
        report, child = self.prepare()
        for command, status in [
            ("from code_under_test import f; assert f() == (1,2,0)", "passed"),
            ("raise SystemExit(3)", "inconclusive"),
            ("pass", "rejected"),
        ]:
            gate = {**GATE, "checks": {"extra": ["{python}", "-c", command]}}
            item = certify(self.log, report, gate, refine_to=child)
            self.assertEqual(item["status"], status)
            self.assertNotIn("refinement", item)
            self.assertFalse(child.exists())

    def test_disagreeing_measurements_never_promote_evidence(self):
        report, child = self.prepare()

        def observation(first, second):
            return {
                "error": None,
                "passed": int(first) + 2 * int(second),
                "checks": {"alternate": first, "unrelated": second},
                "elapsed": 1,
            }

        # Both confirmations reject, for different reasons.
        with patch(
            "mosaic.control.evaluate",
            side_effect=[
                observation(False, False),
                observation(False, False),
                observation(False, False),
                observation(False, True),
                observation(True, False),
            ],
        ):
            result = certify(self.log, report, GATE, refine_to=child)
        self.assertEqual(result["status"], "inconclusive")
        self.assertFalse(child.exists())

    def test_distinct_failures_require_both_regressions(self):
        # Both inputs repair the visible behavior, at the cost of different regressions.
        for i in (0, 1):
            program = tree(1, 2)
            program["code_under_test.py"] += f"left = {i}\nright = {1 - i}\n"
            self.log.record(str(i), "end", program)
        report, out = recover(self.log, budget=0)
        self.assertEqual(report["status"], "selected")
        checks = {
            name: [
                "{python}",
                "-c",
                f"import code_under_test as c; assert getattr(c, '{name}', None)",
            ]
            for name in ("left", "right")
        }
        gate = {**GATE, "checks": {**checks, "unrelated": GATE["checks"]["unrelated"]}}
        child = self.root / "combined"
        receipt = certify(self.log, out / "report.json", gate, refine_to=child)
        update = receipt["refinement"]
        self.assertTrue(update["minimum_cardinality"])
        self.assertEqual(update["checks"], ["left", "right"])
        self.assertEqual(len(update["blocked"]), 2)
        with Ledger(child) as task:
            missed, _ = recover(task, budget=20, reuse=True)
            self.assertEqual(missed["status"], "exhausted")
            result, folder = recover(task, budget=2, reuse=True, propagate=True)
            self.assertEqual(result["status"], "recovered")
            self.assertTrue(result["cross_run_required"])
            self.assertTrue(any(r["decision"].get("arm") == "align" for r in result["trace"]))
            self.assertTrue(audit(task, folder / "report.json")["decision_replay"])
            fresh = {
                **GATE,
                "checks": {
                    "both": [
                        "{python}",
                        "-c",
                        "import code_under_test as c; assert (c.f(), getattr(c,'left',None), getattr(c,'right',None)) == ((1,2,0),1,1)",
                    ]
                },
            }
            checked = certify(task, folder / "report.json", fresh)
            self.assertTrue(checked["new_over_failed_pool"])

    def test_public_probe_and_gate_can_use_the_same_name(self):
        report, child = self.prepare()
        receipt = certify(self.log, report, {**GATE, "checks": {"x": COMMAND}}, refine_to=child)
        self.assertEqual(receipt["refinement"]["gate_names"], {"gate/x": "x"})
        with Ledger(child) as task:
            self.assertEqual(task.ws.spec["probe"], SPEC["probe"])
            self.assertEqual(task.ws.spec["checks"], {"gate/x": COMMAND})

    def test_scope_compatibility(self):
        report, child = self.prepare()
        with self.assertRaisesRegex(ValueError, "repeat"):
            certify(self.log, report, GATE, repeat=1, refine_to=child)
        with self.assertRaisesRegex(ValueError, "individual"):
            certify(
                self.log,
                report,
                {**GATE, "probe": {"names": ["batch"], "argv": ["{python}", "-c", "pass"]}},
                refine_to=child,
            )
        with self.assertRaisesRegex(ValueError, "checkout"):
            certify(self.log, report, {**GATE, "support": ["code_under_test.py"]}, refine_to=child)
        self.assertFalse(child.exists())


class Covers(unittest.TestCase):
    def test_name_collision_keeps_public_and_other_gate_labels_intact(self):
        self.assertEqual(
            gate_names(["bound", "gate/bound"], ["bound", "gate/gate/bound", "other"]),
            {
                "bound": "gate/gate/gate/bound",
                "gate/gate/bound": "gate/gate/bound",
                "other": "other",
            },
        )

    def test_exhaustive_small_tables(self):
        names = ["a", "b", "c", "d"]
        for misses in itertools.combinations(range(1, 16), 3):
            table = {
                str(i): {n: not bool(edge & (1 << j)) for j, n in enumerate(names)}
                for i, edge in enumerate(misses)
            }
            plan = rejection_cover(table)
            optimum = min(
                mask.bit_count() for mask in range(1, 16) if all(mask & edge for edge in misses)
            )
            self.assertTrue(plan["minimum_cardinality"])
            self.assertEqual(len(plan["checks"]), optimum)
            self.assertEqual(plan["blocked"], sorted(table))
            for row in table.values():
                self.assertTrue(any(not row[n] for n in plan["checks"]))
        for table in (
            {},
            {"one": {"a": True}},
            {"one": {"a": None}},
            {"one": {"a": False}, "two": {"b": False}},
        ):
            with self.assertRaises(ValueError):
                rejection_cover(table)


class AlignedReplacements(unittest.TestCase):
    def test_new_files_shared_context_and_unknowns(self):
        from mosaic.edits import Space
        from mosaic.propagation import proposals

        base = {"new.txt": None, "config": "off"}
        versions = [{"new.txt": f"δ={i}\r\nβ={1 - i}\r\n", "config": "on"} for i in (0, 1)]
        previous = Space(base, versions, propagate=True, align=False)
        self.assertEqual(previous.propagated, {})
        space = Space(base, versions, propagate=True)
        a, b = space.originals
        rows = {0: 0, a: 1, b: 2}
        plans = list(proposals(space, rows, {}, 3))
        self.assertEqual(len(plans), 2)
        self.assertEqual(
            {space.render(m)["new.txt"] for m, _ in plans}, {f"δ={i}\r\nβ={i}\r\n" for i in (0, 1)}
        )
        for mask, why in plans:
            self.assertEqual(why["arm"], "align")
            self.assertEqual(space.inputs(mask), a | b)
            self.assertEqual(space.render(mask)["config"], "on")
        self.assertEqual(list(proposals(space, {0: 0, a: 3, b: 2}, {a: 2}, 3)), [])
        self.assertEqual(list(proposals(space, {0: 0, a: 1}, {}, 3)), [])
        self.assertEqual(list(proposals(space, {0: 0, a: 1, b: 1}, {}, 3)), [])

    def test_skip_distinct_context_and_single_changes(self):
        from mosaic.edits import Space

        base = {"target": None, "extra": "a"}
        versions = [{"target": "a=0\nb=0\n", "extra": "b"}, {"target": "a=1\nb=1\n", "extra": "a"}]
        self.assertFalse(Space(base, versions, propagate=True).propagated)
        versions[0] = {"target": "a=0\nb=1\n", "extra": "a"}
        self.assertFalse(Space(base, versions, propagate=True).propagated)
