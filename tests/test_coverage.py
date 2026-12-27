import json

from test_engine import SPEC, Project, tree

from mosaic.audit import audit
from mosaic.engine import profile_identity, recover
from mosaic.execution import discover
from mosaic.workspace import git


class CoverageTests(Project):
    def scenario(self):
        program = "def total(a,b):\n    return a-b\n\n\ndef text(value):\n    return str(value)\n"
        source = self.repo / "code_under_test.py"
        source.write_text(program)
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_behavior.py").write_text("""import unittest
from code_under_test import total,text

class Behaviors(unittest.TestCase):
    def test_sum(self):
        self.assertEqual(total(4,1),5)
    def test_text(self):
        self.assertEqual(text(-2),'-2')
""")
        git(self.repo, "add", "code_under_test.py", "tests")
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "pin",
        )
        task = discover(self.repo, "HEAD", SPEC["paths"], "add and format", "tests", "test*.py", 30)
        log = self.create(self.root / "profiled", task)
        correct = program.replace("a-b", "a+b")
        wrong = correct.replace("str(value)", "int(value)")
        log.record("input", "terminal", {source.name: wrong})
        return log, correct

    def test_repair_cost_and_coverage_footprint(self):
        log, correct = self.scenario()
        result, out = recover(log, coverage=True, budget=1)
        self.assertEqual(result["status"], "recovered")
        self.assertEqual(result["trace"][-1]["decision"]["arm"], "transfer")
        self.assertEqual(result["cost"]["profiles"], 2)
        self.assertEqual(result["cost"]["profile_errors"], 0)
        self.assertEqual(result["cost"]["test_processes"], 7)
        self.assertTrue(result["new_over_failed_pool"])
        self.assertEqual(
            log.ws.apply((out / "solution.patch").read_bytes()), {"code_under_test.py": correct}
        )
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])
        for key, link in result["profiles"].items():
            raw = log.evidence(key, profile_identity(result["fingerprint"]), link)
            self.assertEqual(raw["hits"]["code_under_test.py"], {"2": 1, "6": 2})
            self.assertNotIn("return", json.dumps(raw))
        key, link = next(iter(result["profiles"].items()))
        with log.db:
            log.db.execute("UPDATE evidence SET record='{}' WHERE seq=?", (link["evidence"],))
        with self.assertRaisesRegex(ValueError, "record bytes"):
            audit(log, out / "report.json")

    def test_reuse_does_not_mix_profiles_with_regular_outcomes(self):
        log, correct = self.scenario()
        result, _ = recover(log, coverage=True, budget=1)
        old = log.latest()
        again, out = recover(log, coverage=True, budget=1, reuse=True)
        self.assertEqual(again["tree"], result["tree"])
        self.assertEqual(again["carried_from"], old)
        self.assertEqual(again["profiles"], {})
        self.assertEqual(again["cost"]["test_processes"], 3)
        self.assertTrue(audit(log, out / "report.json")["consistent"])
        log.record("second", "ready", {"code_under_test.py": correct})
        final, _ = recover(log, coverage=True, budget=1, reuse=True)
        self.assertEqual(final["status"], "selected")
        self.assertEqual(final["cost"]["profiles"], 0)

    def two_sites(self, spec):
        source = self.repo / "code_under_test.py"
        source.write_text("x = 0\n\n\nz = 0\n\n\ndef f(): return x, 0, z\n")
        git(self.repo, "add", source.name)
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=local@example.com",
            "commit",
            "-qm",
            "separate edits",
        )
        log = self.create(self.root / "two", spec)
        log.record(
            "agent", "terminal", {source.name: "x = 1\n\n\nz = 3\n\n\ndef f(): return x, 0, z\n"}
        )
        return log

    def test_single_region_cannot_generate_a_new_transfer(self):
        self.log.record("agent", "terminal", tree(1, 0, 8))
        report, out = recover(self.log, budget=1, coverage=True)
        self.assertEqual(report["profile_plan"], "on-demand-v3")
        self.assertEqual(report["profiles"], {})
        self.assertEqual(report["attempts"], 1)
        self.assertTrue(audit(self.log, out / "report.json")["decision_replay"])

    def test_profiled_verdict_cannot_replace_the_real_one(self):
        changed = """import json,os
from code_under_test import f
v=f()
checks=dict(first=v[0]==1,last=v[2]==0)
print(json.dumps({'checks':dict(first=True,last=True),'hits':{}} if 'MOSAIC_COVERAGE' in os.environ else checks))
"""
        spec = {**SPEC, "probe": {"argv": ["{python}", "-c", changed], "names": ["first", "last"]}}
        log = self.two_sites(spec)
        report, out = recover(log, budget=1, coverage=True)
        self.assertEqual(report["cost"]["profile_errors"], 1)
        self.assertTrue(
            all(r["error"] == "profile changed an outcome" for r in report["profiles"].values())
        )
        self.assertTrue(audit(log, out / "report.json")["consistent"])
        self.assertNotEqual(report["status"], "selected")
        self.assertNotEqual(report["trace"][1]["passed"], log.ws.target)
        self.assertNotEqual(report["trace"][-1]["decision"].get("arm"), "transfer")

    def test_missing_profile_data_falls_back_and_never_spends_a_proposal(self):
        log = self.two_sites(SPEC)
        report, out = recover(log, budget=1, coverage=True)
        self.assertEqual(report["cost"]["profile_errors"], 1)
        self.assertEqual(report["attempts"], 1)
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])
        with self.assertRaisesRegex(ValueError, "coverage requires"):
            log = self.create(
                self.root / "plain",
                {"version": 1, "checks": {"check": ["false"]}, "goal": "x", "paths": SPEC["paths"]},
            )
            recover(log, coverage=True)

    def test_transfer_to_an_uncovered_assignment_with_audited_origin(self):
        source = self.repo / "code_under_test.py"
        base = "def read():\n    return None\n\n\ndef write():\n    return None\n"
        source.write_text(base)
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_settings.py").write_text("""import unittest
from code_under_test import read,write
class Tests(unittest.TestCase):
    def test_read(self): self.assertIs(read(),True)
    def test_write(self): self.assertIs(write(),True)
""")
        git(self.repo, "add", "tests", source.name)
        git(
            self.repo,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-qm",
            "paired settings",
        )
        spec = discover(
            self.repo, "HEAD", SPEC["paths"], "enable read and write", "tests", None, 120
        )
        log = self.create(self.root / "settings", spec)
        partial = base.replace("return None", "enabled = True\n    return enabled", 1).replace(
            "return None", "enabled = False\n    return enabled"
        )
        log.record("one", "partial", {source.name: partial})
        report, out = recover(log, budget=1, coverage=True)
        self.assertEqual(report["status"], "recovered")
        self.assertTrue(report["new_over_failed_pool"])
        self.assertFalse(report["cross_run_required"])
        self.assertEqual(report["cost"]["profiles"], 1)
        self.assertEqual(report["cost"]["test_processes"], 6)
        self.assertEqual(len(report["confirmations"]), 2)
        reason = report["trace"][-1]["decision"]
        self.assertEqual(reason["arm"], "assignment")
        self.assertEqual((reason["source"], reason["destination"]), (2, 7))
        self.assertEqual((reason["support"], reason["missing"]), (1, 2))
        self.assertIn(str(reason["edit"]), report["assignments"])
        self.assertEqual(set(map(tuple, report["donors"].values())), {("one",)})
        self.assertEqual(
            log.ws.apply((out / "solution.patch").read_bytes())[source.name],
            partial.replace("False", "True"),
        )
        self.assertTrue(audit(log, out / "report.json")["decision_replay"])
