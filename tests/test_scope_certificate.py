"""Test global claims independently over complete, small Boolean program spaces."""

import itertools
from copy import deepcopy

from test_engine import Project
from test_factors import grid
from test_isolation import check, seed

from mosaic.audit import audit
from mosaic.control import reproduce
from mosaic.diagnosis import diagnose
from mosaic.edits import Space
from mosaic.engine import recover
from mosaic.factors import certificate
from mosaic.workspace import canonical, digest


def measured(rows):
    return [{"mask": m, "passed": v} for m, v in rows.items()]


class ScopeCertificates(Project):
    def test_full_domain_from_two_physical_projections(self):
        log = self.create(
            self.root / "proof",
            {
                "version": 1,
                "goal": "Expose a contradictory pair",
                "paths": ["a", "b"],
                "checks": {
                    "present": check("P('a').exists()"),
                    "absent": check("not P('a').exists()"),
                    "joint": check("True"),
                },
                "isolate": {"present": ["a"], "absent": ["a"]},
            },
        )
        seed(log)
        report, folder = recover(log, reuse=True, budget=0)
        self.assertFalse(report["exhaustive"])
        self.assertEqual(report["residual"]["scope"], "observed")
        self.assertEqual(report["universe"], 4)
        self.assertEqual(len(report["trace"]), 3)
        proof = report["scope_certificate"]
        self.assertEqual(proof["conflict"]["checks"], ["absent", "present"])
        self.assertTrue(proof["conflict"]["minimum_cardinality"])
        self.assertEqual(proof["minimum_missing"], {"count": 1, "nodes": 3, "relevant_edits": 1})
        self.assertEqual(reproduce(log, folder / "next.json")["scope_certificate"], proof)
        self.assertTrue(audit(log, folder / "report.json")["consistent"])
        alternate = deepcopy(report)
        alternate["scope_certificate"]["minimum_missing"]["count"] = 2
        fake = folder.parent / digest(alternate)[:20]
        fake.mkdir()
        (fake / "report.json").write_text(canonical(alternate))
        with self.assertRaisesRegex(ValueError, "scope certificate"):
            audit(log, fake / "report.json")

    def test_every_pair_of_two_argument_functions_with_a_shared_path(self):
        space = grid(3)
        names = ["left", "right", "joint"]
        scopes = {"left": ["0", "1"], "right": ["1", "2"]}
        blocked = available = 0
        for f, g in itertools.product(range(16), repeat=2):
            all_rows = {m: 4 | (f >> (m & 3) & 1) | ((g >> (m >> 1) & 1) << 1) for m in range(8)}
            # Every local projection but only half of the global programs.
            partial = {m: v for m, v in all_rows.items() if m & 1 == m >> 2}
            if 7 in partial.values():
                continue
            task = diagnose(partial, names, False)
            proof = certificate(space, names, scopes, measured(partial), task) or {}
            true_gap = 3 - max(r.bit_count() for r in all_rows.values())
            core = sum(1 << names.index(n) for n in task["incompatible"])
            self.assertEqual("conflict" in proof, all(r & core != core for r in all_rows.values()))
            self.assertEqual("minimum_missing" in proof, len(task["missing"]) == true_gap)
            if true_gap:
                blocked += 1
            else:
                available += 1
                self.assertFalse(proof)
        self.assertGreater(blocked, 0)
        self.assertGreater(available, 0)

    def test_relevant_bits_only_and_no_claim_from_missing_commands(self):
        space = grid(100)
        names = ["local", "joint"]
        scopes = {"local": ["0"]}
        rows = {0: 2, space.originals[0]: 2}
        task = diagnose(rows, names, False)
        trace = measured(rows)
        proof = certificate(space, names, scopes, trace, task)
        self.assertEqual(proof["conflict"]["relevant_edits"], 1)
        self.assertEqual(proof["minimum_missing"]["count"], 1)
        self.assertIsNone(certificate(space, names, scopes, trace, task, limit=2))
        self.assertIsNone(certificate(space, names, {}, trace, task))
        self.assertIsNone(certificate(space, names, scopes, trace[:1], task))
        trace[-1]["unknown"] = 1
        self.assertIsNone(certificate(space, names, scopes, trace, task))
        trace[-1]["passed"] = None
        self.assertIsNone(certificate(space, names, scopes, trace, task))

    def test_conflicting_edits_and_two_forced_losses(self):
        base = {"x": None, "y": None, "z": None}
        space = Space(base, [{**base, "x": "one"}, {**base, "x": "two"}, {**base, "y": "on"}])
        names = ["x", "y", "joint"]
        scopes = {"x": ["x"], "y": ["y"]}
        rows = {0: 4, **{m: 4 for m in space.originals}}
        proof = certificate(space, names, scopes, measured(rows), diagnose(rows, names, False))
        self.assertEqual(proof["minimum_missing"]["count"], 2)
        self.assertEqual(proof["conflict"]["checks"], ["x"])
        self.assertFalse(space.valid(space.originals[0] | space.originals[1]))
