"""Check re-identified reports against the actual derivation."""

import copy
import json

from test_engine import Project, tree

from mosaic.audit import audit
from mosaic.engine import recover
from mosaic.workspace import digest


class ReportTests(Project):
    def test_canonical_report_fields_and_independent_confirmations(self):
        self.log.record("one", "final", tree(1, 0, 8))
        self.log.record("two", "final", tree(0, 2, 9))
        original, folder = recover(self.log, budget=10, propagate=True)
        self.assertTrue(original["conflicts"])
        self.assertEqual(original["status"], "recovered")
        self.assertTrue(audit(self.log, folder / "report.json")["consistent"])

        def mutation(name, fn):
            with self.subTest(name=name):
                report = copy.deepcopy(original)
                fn(report)
                new = folder.parent / digest(report)[:20]
                self.assertNotEqual(new, folder)
                new.mkdir()
                (new / "report.json").write_text(json.dumps(report))
                (new / "solution.patch").write_bytes((folder / "solution.patch").read_bytes())
                with self.assertRaises(ValueError):
                    audit(self.log, new / "report.json")

        mutation("conflicts", lambda r: r.update(conflicts={}))
        for field in ("wrappers", "hints", "requires", "inversions", "exchanges"):
            mutation(field, lambda r, field=field: r[field].update({"9": 1}))
        mutation("propagation version", lambda r: r.update(propagation_version=6.0))
        mutation("handoff version", lambda r: r.update(handoff_version=True))
        mutation("report version", lambda r: r.update(version=True))
        mutation("coordinate type", lambda r: r["edits"]["1"].update(file=0))
        mutation("verdict type", lambda r: r["trace"][0]["checks"].update(x=0))
        mutation("trace mask", lambda r: r["trace"][0].update(mask=False))
        mutation("repeat", lambda r: r["confirmations"].__setitem__(1, r["confirmations"][0]))
        mutation("charge", lambda r: r["cost"].update(test_processes=0))
        mutation("cache", lambda r: r["cost"].update(cache_hits=True))
        mutation("novelty type", lambda r: r.update(new_over_failed_pool=1))
        mutation("underclaim", lambda r: r.update(new_over_failed_pool=False))
        mutation("unknowns", lambda r: r.update(invalid_observations=["missing"]))
        mutation("universe", lambda r: r.update(universe=99999))
        mutation("false inference charge", lambda r: r["cost"].update(recovery_model_calls=1))
        mutation("timing", lambda r: r["cost"].update(test_wall_seconds=-1.0))
        mutation("first hit", lambda r: r.update(first_hit=0))
        self.assertTrue(audit(self.log, folder / "report.json")["consistent"])
        path = folder / "report.json"
        path.write_text('{"version":1,' + json.dumps(original)[1:])
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            audit(self.log, path)
