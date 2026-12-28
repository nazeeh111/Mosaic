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


class SparseGate(Project):
    def rejected(self, programs, total=False):
        for i, candidate in enumerate(programs):
            self.log.record(str(i), "end", candidate)
        parent, folder = recover(self.log, budget=0)
        self.assertIsNotNone(parent["winner"])
        self.assertTrue(parent["invalid_observations"])
        path = self.root / "strengthened"
        # A different checker can reject a well-formed but wrong return
        # even when tuple unpacking stops the original probe.
        extra = {
            "size": [
                "{python}",
                "-c",
                "from code_under_test import f; assert len(f()) == " + ("4" if total else "5"),
            ]
        }
        result = certify(
            self.log, folder / "report.json", {**GATE, "checks": extra}, refine_to=path
        )
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["refinement"]["checks"], ["size"])
        return self.enterContext(Ledger(path)), result["refinement"]

    def test_a_crash_contributes_only_its_independent_rejection(self):
        bad = {"code_under_test.py": "def f(): return (1, 4, 3, 2)\n"}
        child, receipt = self.rejected([tree(1, 2), bad])
        self.assertEqual(receipt["inherited_rejections"], 2)
        report, folder = recover(child, budget=0, reuse=True)
        self.assertEqual(report["cost"]["cache_hits"], 2)
        self.assertEqual(report["cost"]["test_processes"], 6)
        self.assertEqual(report["residual"]["missing"], ["size"])
        self.assertEqual(report["residual"]["incompatible"], ["size"])
        self.assertTrue(report["residual"]["core_minimum_cardinality"])
        (partial,) = [x for x in report["trace"] if x.get("unknown")]
        self.assertEqual(partial["checks"], {"size": False})
        self.assertEqual(partial["unknown"], 7)
        self.assertEqual(partial["inherited"]["gate"], receipt["gate_projection"])
        proof = audit(child, folder / "report.json")
        self.assertTrue(proof["decision_replay"])
        self.assertEqual(reproduce(child, folder / "next.json")["missing"], ["size"])
        # An unobserved public verdict cannot grant a pass. With no
        # reuse, the same failed probe must remain inconclusive.
        cold, _ = recover(child, budget=0, reuse=False)
        self.assertEqual(cold["status"], "inconclusive")
        basis = json.loads(
            child.db.execute("SELECT value FROM meta WHERE key='basis'").fetchone()[0]
        )
        basis["gate"]["columns"][partial["tree"]]["size"] = True
        with child.db:
            child.db.execute("UPDATE meta SET value=? WHERE key='basis'", (json.dumps(basis),))
        with self.assertRaisesRegex(ValueError, "inherited"):
            audit(child, folder / "report.json")

    def test_positive_gate_alone_cannot_resolve_a_broken_public_check(self):
        bad = {"code_under_test.py": "def f(): return (1, 4, 3, 2)\n"}
        child, receipt = self.rejected([tree(1, 2), bad], total=True)
        self.assertEqual(receipt["inherited_rejections"], 1)
        report, folder = recover(child, budget=0, reuse=True)
        self.assertEqual(report["status"], "inconclusive")
        self.assertIsNone(report["winner"])
        self.assertFalse((folder / "next.json").exists())
        task = json.loads((folder / "recheck.json").read_bytes())
        (unavailable,) = task["programs"]
        code, info = run_cli(*unavailable["inspect"][1:])
        self.assertEqual(code, 0)
        self.assertTrue(info["error"])
        self.assertEqual(info["tree"], unavailable["tree"])
        code, outcome = run_cli(*unavailable["verify"][1:])
        self.assertEqual(code, 2)
        self.assertEqual(len(outcome["runs"]), 2)
        self.assertTrue(all(row["error"] for row in outcome["runs"]))
        self.assertTrue(audit(child, folder / "report.json")["decision_replay"])
        unavailable["verify"][-1] = "99"
        (folder / "recheck.json").write_text(json.dumps(task))
        with self.assertRaisesRegex(ValueError, "recheck"):
            audit(child, folder / "report.json")

    def test_replay_all_commands_if_the_sparse_program_might_be_the_best(self):
        bad = {"code_under_test.py": "def f(): return (0,)\n"}
        # The unknown row has fewer edits than the observed public pass.
        child, _ = self.rejected([tree(1, 2), bad])
        report, folder = recover(child, budget=0, reuse=True)
        self.assertEqual(report["status"], "inconclusive")
        self.assertTrue(any(r["role"] == "retry" for r in report["trace"]))
        self.assertTrue(audit(child, folder / "report.json")["decision_replay"])
