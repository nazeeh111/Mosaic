"""A trace can suggest simultaneous experiments. All acceptance still needs execution."""

import contextlib
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path

from test_engine import Project

from mosaic.audit import audit
from mosaic.cli import main
from mosaic.edits import Space
from mosaic.engine import recover, solve
from mosaic.execution import capture, discover
from mosaic.ledger import Ledger
from mosaic.trace_map import links, partition, shifted
from mosaic.workspace import digest, git

SOURCE = """def read():
    return 0

def sign():
    return 0

def left():
    return 0

def right():
    return 0
"""
SUITE = """import unittest
from service import left, read, right, sign
class Contract(unittest.TestCase):
    def test_record(self):
        self.assertEqual((read(),left()), (1,0))
    def test_dispatch(self):
        self.assertEqual((sign(),right()), (0,1))
    def test_all(self):
        self.assertEqual((read(),sign(),left(),right()), (1,0,0,1))
"""


def with_ones(*names):
    result = SOURCE
    for n in names:
        prefix = f"def {n}():\n    return "
        result = result.replace(prefix + "0", prefix + "1")
    return result


class TraceMapTests(Project):
    def exercise(self, runner):
        path = self.repo / "service.py"
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_contract.py").write_text(SUITE)
        path.write_text(SOURCE)
        git(self.repo, "add", "--", "tests", "service.py")
        git(
            self.repo,
            "-c",
            "user.name=Demo",
            "-c",
            "user.email=demo@example.org",
            "commit",
            "-qm",
            "contract",
        )
        state = self.root / "rescue"
        args = [
            "--state",
            str(state),
            "rescue",
            "--repo",
            str(self.repo),
            "--runner",
            runner,
            "--coverage",
            "--json",
            "--budget",
            "2",
            "--timeout",
            "180",
        ]
        for a, b in (("read", "left"), ("sign", "right")):
            path.write_text(with_ones(a, b))
            change = self.root / f"{a}.patch"
            change.write_bytes(git(self.repo, "diff", "--", path.name))
            args.append(str(change))
        path.write_text(SOURCE)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = main(args)
        self.assertEqual(rc, 0, out.getvalue()[:500])
        answer = json.loads(out.getvalue())
        report = json.loads(Path(answer["report"]).read_bytes())
        self.assertEqual(report["map_version"], 1)
        self.assertEqual([r["passed"] for r in report["trace"][:3]], [0, 0, 0])
        self.assertEqual(
            [r["decision"]["arm"] for r in report["trace"][3:]], ["trace-map", "trace-map"]
        )
        self.assertEqual(report["cost"]["profiles"], 1)
        self.assertEqual(report["cost"]["test_processes"], 8)
        self.assertTrue(report["new_over_failed_pool"] and report["cross_run_required"])
        with Ledger(state) as ledger:
            result = ledger.ws.apply(Path(answer["patch"]).read_bytes())
            self.assertEqual(result, {"service.py": with_ones("read", "right")})
            self.assertTrue(audit(ledger, answer["report"])["decision_replay"])

    def test_unittest_registers_a_map_and_two_experiments(self):
        self.exercise("unittest")

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "optional adapter")
    def test_pytest_registers_a_map_and_two_experiments(self):
        self.exercise("pytest")

    def stages(self):
        source = self.repo / "stages.py"
        code = "".join(f"def {name}():\n    return 0\n\n" for name in "abcdef")
        source.write_text(code)
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_path.py").write_text("""import unittest
from stages import a,b,c,d,e,f

class Path(unittest.TestCase):
    def test_one(self):
        self.assertTrue(a())
        self.assertTrue(c())
        self.assertFalse(e())

    def test_two(self):
        self.assertTrue(b())
        self.assertTrue(d())
        self.assertFalse(f())
""")
        git(self.repo, "add", "--", "tests", source.name)
        git(
            self.repo,
            "-c",
            "user.name=Demo",
            "-c",
            "user.email=demo@example.org",
            "commit",
            "-qm",
            "stages",
        )
        spec = discover(self.repo, "HEAD", [source.name], "restore both paths", "tests", None, 180)
        log = self.create(self.root / "stages", spec)

        def version(chars):
            text = code
            for c in chars:
                key = f"def {c}():\n    return "
                text = text.replace(key + "0", key + "1")
            return {source.name: text}

        return log, version

    def test_failing_trial_reveals_the_next_step_and_survives_resume(self):
        log, version = self.stages()
        for chars in ("ace", "bdf"):
            log.record(chars, "terminal", version(chars))
        failed, first = recover(log, budget=1, reuse=True, coverage=True)
        self.assertEqual(failed["status"], "budget")
        self.assertEqual({r["passed"] for r in failed["trace"]}, {0})
        self.assertEqual(len(failed["profiles"]), 1)
        self.assertTrue(audit(log, first / "report.json")["decision_replay"])
        out, folder = recover(log, budget=1, reuse=True, coverage=True)
        self.assertEqual(out["status"], "recovered")
        self.assertEqual(out["tree"], digest(version("abcd")))
        self.assertEqual(out["attempts"], 1)
        self.assertEqual(len(out["profiles"]), 2)
        self.assertIn(digest(version("ab")), out["profiles"])
        self.assertTrue(out["profiles"][digest(version(""))]["cached"])
        self.assertEqual(out["cost"]["test_processes"], 5)
        self.assertTrue(audit(log, folder / "report.json")["decision_replay"])

    def test_live_worker_gets_a_verified_repair_and_newly_reached_stages(self):
        log, version = self.stages()
        out = self.root / "live.json"
        before = version("abcdef")["stages.py"]
        worker = f"""import sys,json
from pathlib import Path
sys.path.insert(0,{str(Path(__file__).resolve().parents[1])!r})
from mosaic.feedback import probe
path=Path("stages.py")
path.write_text({before!r})
answer=probe("try")
assert path.read_text()=={before!r}
Path({str(out)!r}).write_text(json.dumps(answer))
raise SystemExit(13)
"""
        outcome = capture(
            log,
            "traced",
            [sys.executable, "-B", "-c", worker],
            interval=360,
            timeout=300,
            feedback=1,
            coverage=True,
        )
        self.assertEqual(outcome["exit"], 13)
        reply = json.loads(out.read_bytes())
        self.assertEqual(reply["status"], "recovered")
        self.assertEqual(reply["current"]["gained"], [])
        self.assertEqual(reply["profiles"], 2)
        self.assertEqual(reply["test_processes"], 8)
        self.assertEqual(reply["best"]["tree"], digest(version("abcd")))
        reached = reply["new_regions"]
        self.assertEqual({r["base_edit_line"] for r in reached}, {8, 11})
        self.assertEqual({r["tree"] for r in reached}, {digest(version("ab"))})
        self.assertEqual(reply["patch"]["relative_to"], digest(version("abcdef")))
        self.assertTrue(
            audit(log, log.state / "results" / reply["report"] / "report.json")["consistent"]
        )

    def test_profile_windows_follow_moved_functions(self):
        before = "def first():\n    return 0\n\ndef next_one():\n    return 0\n"
        after = before.replace("return 0", "x=1\n    return x", 1).replace("return 0", "return 2")
        space = Space({"f.py": before}, [{"f.py": after}])
        self.assertEqual(len(space.items), 2)
        windows = shifted(space, {"f.py": [(1, 1, 2), (2, 4, 5)]}, space.full)
        self.assertEqual(windows["f.py"], [(1, 1, 3), (2, 5, 6)])
        self.assertEqual(links(windows, {"f.py": {"3": 1, "6": 2}}), {1: 1, 2: 2})

    def test_overlapping_and_global_checks(self):
        blocks = {"joined": [(1, 1, 2), (2, 4, 5), (4, 6, 7), (8, 9, 10)]}
        hits = {"joined": {"2": 1 | 4 | 8, "4": 1 | 4, "6": 2 | 4, "9": 2 | 4}}
        self.assertEqual(partition(links(blocks, hits), 7), {3: 9, 12: 2})

    def test_wrong_or_missing_map_cannot_create_a_pass(self):
        space = Space(
            {"service.py": SOURCE},
            [{"service.py": with_ones("read", "left")}, {"service.py": with_ones("right", "sign")}],
        )
        for hits in (None, {}, {"service.py": {"2": 1, "5": 1, "8": 2, "11": 2}}):
            calls = []

            def measure(tree, role, calls=calls):
                calls.append(role)
                # Contradict the stated scopes. No program meets both checks.
                ok = int(
                    "def right():\n    return 1" in tree["service.py"]
                    and "def read():\n    return 1" in tree["service.py"]
                )
                return {"passed": ok}

            r = solve(
                space,
                ["a", "b"],
                measure,
                budget=5,
                coverage=lambda t, v, profile=hits: profile,
                map_tests=True,
            )
            self.assertIsNone(r["winner"])
            self.assertEqual(len(calls), 3 + r["attempts"])
            self.assertLessEqual(r["attempts"], 5)
            self.assertIn("b", r["residual"]["missing"])
