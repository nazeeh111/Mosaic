"""The question is evidence. A reviewer, never an observed answer, changes the contract."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from collections import namedtuple
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from mosaic import challenge_inputs as inputs
from mosaic.audit import audit
from mosaic.challenge import describe, select
from mosaic.challenge_probe import portable
from mosaic.cli import main
from mosaic.engine import recover
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git


class Proposals(unittest.TestCase):
    def test_linked_text_changes_keep_structure(self):
        source = ["price=2024/09/01T09:11", "id: [join] = [join]", "+3"]
        trials = {new for _, new in inputs.structured(source)}
        self.assertIn("price=2024/09/31T09:11", trials)
        self.assertIn("price=2024/02/29", trials)
        self.assertIn("id: [*join*] = [*join*]", trials)
        self.assertIn("++3", trials)

    def test_cross_the_actual_length_boundary_with_the_delimiter_intact(self):
        versions = [
            {"src/lib.py": f"def show(s): return len(s) {op} 37 and s.endswith('!')"}
            for op in (">=", ">")
        ]
        call, fns = inputs.identify(versions, None)
        self.assertEqual(call, "src/lib.py:show")
        calls = list(inputs.generate(fns, []))
        self.assertIn(["a" * 36 + "!"], calls[:24])
        self.assertEqual(calls, list(inputs.generate(fns, [])))

    def test_never_executes_test_expressions(self):
        files = {
            "test_f.py": (b"assert fn(1) == 73\nfn(open('file'))\nfn([3,2])\nfn(*args)", False)
        }
        self.assertEqual(list(inputs.examples(files, "fn")), [[1], [[3, 2]]])
        for invalid in (None, [float("inf")], "abc", [2**128]):
            with self.assertRaises(ValueError):
                inputs.arguments(invalid)

    def test_observed_call_beats_shorter_speculative_disagreement(self):
        values = ({"returns": 1}, {"returns": 0})
        self.assertEqual(select([[], [9, 4]], [values, values], [[9, 4]]), 1)

    def test_module_examples_normalize_only_contiguous_literals(self):
        src = (
            "def add(a, /, b, c=0): return a+b+c\n"
            "# >>> add(3, c=4, b=5)\n# 12\n# >>> add(3, c=5)\n"
            "# >>> add(a=2,b=3)\n# >>> add(2,b=other())\n# >>> add(4, 5)\n"
        )
        fn = inputs.parse(src).body[0]
        sample = list(inputs.examples({}, "add", fn, src))
        self.assertEqual(sample, [[3, 5, 4], [4, 5]])

    def test_tried_string_edits_come_from_the_implementation_and_not_new_tests(self):
        base = {"lib.py": "def emit(s): return s.endswith('?')", "test_f.py": ""}
        new = {"lib.py": "def emit(s): return s.endswith('!')", "test_f.py": "emit('secret')"}
        edits = list(inputs.distinct(inputs.edit_tokens([base, new])))
        self.assertEqual(edits, ["!", "?"])
        # A single nearby change can preserve a structured prefix.
        seeds = [["channel/3"]]
        sample = list(inputs.around_examples(seeds, edits))
        self.assertIn(["channel/3!"], sample[:4])
        self.assertEqual(sample, list(inputs.around_examples(seeds, edits)))

    def test_answer_types_and_unsupported_values(self):
        point = namedtuple("Point", "row col")
        self.assertNotEqual(portable(point(1, 2)), portable((1, 2)))
        self.assertEqual(portable(point(1, 2))["record"][1:], [["row", "col"], [1, 2]])
        self.assertNotEqual(inputs.key(portable(1)), inputs.key(portable(True)))
        self.assertNotEqual(portable([[1]]), portable([(1,)]))
        self.assertNotEqual(portable((1,)), portable({"tuple": [1]}))
        for v in (object(), float("inf"), [[]] * 150, [[0] * 100] * 30):
            with self.assertRaises(ValueError):
                portable(v)

    def test_sorted_inputs_inform_ranking_without_excluding_other_shapes(self):
        rows = [({"returns": 0}, {"returns": 1})] * 2
        options = [[[1, 1, 0]], [[0, 2, 2, 5]]]
        self.assertEqual(select(options, rows, [[[1, 2, 3, 4]]]), 1)
        self.assertEqual(select(options, rows, [[[1, 2, 3]], [[1, 3, 2]]]), 0)
        self.assertEqual(select(options[:1], rows[:1], [[[1, 2, 3]]]), 0)
        self.assertIn([[1, 2, 2, 3]], list(inputs.around_examples([[[1, 2, 3]]], [])))

    def test_cross_numeric_boundaries_without_dropping_correlated_arguments(self):
        calls = list(inputs.numeric_calls([[64.0, 11, True], [3, 8, 4]], "BOUND = 432"))
        self.assertIn([432.0, 11, True], calls)
        self.assertIn([0, 0, 0], calls)

    def test_duplicates_cannot_turn_a_weaker_question_into_the_best_split(self):
        # The 2:2 split eliminates at least two behaviors. Duplicate the
        # first version ten times. A majority count would favor isolating it.
        rows = [[0, 1, 1, 1], [0, 0, 1, 1], [0, 0, 0, 1]]
        answers = [[{"returns": v} for v in (*row, *([row[0]] * 10))] for row in rows]
        self.assertEqual(select([[0], [12345], [1]], answers), 1)
        self.assertIsNone(select([[1]], [(None, {"returns": 1})]))
        self.assertEqual(select([[1]], [({"raises": "A"}, {"raises": "B"})]), 0)


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(tmp).resolve()
        self.repo = self.root / "repo with spaces"
        self.repo.mkdir()
        self.enterContext(contextlib.chdir(self.repo))
        git(self.repo, "init", "-q", "-b", "main")
        self.src = self.repo / "sample.py"

    def commit(self, src):
        self.src.write_text(src, encoding="utf-8")
        git(self.repo, "add", ".")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "version",
        )

    def run_cli(self, *args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        self.assertEqual(code, expected, err.getvalue() + out.getvalue()[:360])
        return json.loads(out.getvalue()) if out.getvalue() else err.getvalue()

    def test_automatic_pinned_git_review_and_regression_outside_mosaic(self):
        self.commit("def show(s): return len(s)>=37 and s.endswith('!')\n")
        self.commit("def show(s): return len(s)>37 and s.endswith('!')\n")
        self.src.write_text("do not touch")
        result = self.run_cli("challenge", "--git", "HEAD^", "HEAD", "--budget", "32")
        self.assertEqual(result["status"], "difference")
        self.assertEqual(result["call"], "sample.py:show")
        self.assertEqual(len(result["arguments"][0]), 37)
        self.assertEqual(result["cost"]["recovery_model_calls"], 0)
        self.assertEqual(result["cost"]["calls"], 4 * result["observations"]["attempted"] + 4)
        self.assertFalse((self.repo / ".mosaic").exists())
        self.assertEqual(self.src.read_text(), "do not touch")
        a, b = result["choices"]
        self.assertEqual(a["result"], {"returns": True})
        self.assertEqual(b["result"], {"returns": False})
        test = self.repo / "test_review.py"
        command = result["replay"][1:]
        self.assertIn(
            "choice",
            self.run_cli(*command, "--accept", "invented", "--test", str(test), expected=2),
        )
        self.assertFalse(test.exists())
        recorded = self.run_cli(*command, "--accept", b["id"], "--test", str(test))
        self.assertEqual(recorded["test"]["versions_checked"], 2)
        self.assertEqual(recorded["test"]["sha256"], digest(test.read_bytes()))
        self.assertNotIn("import mosaic", test.read_text())
        self.assertIn(
            "destination",
            self.run_cli(*command, "--accept", a["id"], "--test", str(test), expected=2),
        )
        self.assertEqual(self.src.read_text(), "do not touch")
        self.src.write_bytes(git(self.repo, "show", "HEAD:sample.py"))
        run = subprocess.run(
            [sys.executable, "-I", "-B", str(test)], capture_output=True, timeout=30, check=False
        )
        self.assertEqual(run.returncode, 0, run.stderr)

    @unittest.skipUnless(find_spec("pytest"), "requires pytest")
    def test_trace_recovers_public_wrapper_and_unmutated_fixture(self):
        (self.repo / "api.py").write_text(
            "from sample import Encoder\n"
            "def render(parts, extra=False, *, config=None):\n"
            "    return Encoder().write(parts)\n"
        )
        test = self.repo / "test_user.py"
        test.write_text(
            "import pytest\nfrom api import render\n"
            "@pytest.fixture\ndef parts(): return ['prefix-' + 'word']\n"
            "def test_render(parts): assert render(parts) == 'ok'\n"
        )
        for fix in ("?", "!"):
            self.commit(
                "class Encoder:\n"
                "    def write(self, parts):\n"
                "        word = parts.pop()\n"
                f"        return 'extra' if word.endswith({fix!r}) else 'ok'\n"
            )
        test.write_text("raise AssertionError('uncommitted')\n")
        cmd = ["challenge", "--git", "HEAD^", "HEAD"]
        result = self.run_cli(*cmd, "--pytest", "test_user.py::test_render")
        self.assertEqual(result["call"], "api.py:render")
        self.assertEqual(result["trace"]["phases"], {"passed": 1})
        self.assertEqual(result["trace"]["examples"], 1)
        self.assertEqual(result["cost"]["tests"], 1)
        self.assertEqual(result["status"], "difference")
        self.assertIn(result["arguments"][0][0][-1], "!?")
        self.assertNotIn("--pytest", result["replay"])
        self.assertEqual(self.run_cli(*result["replay"][1:])["choices"], result["choices"])
        self.assertIn("uncommitted", test.read_text())
        for bad in ("../test_user.py", "-p", "--collect-only", "/"):
            self.assertIn("tracked test path", self.run_cli(*cmd, "--pytest=" + bad, expected=2))

    @unittest.skipUnless(find_spec("pytest"), "requires pytest")
    def test_capture_requires_passing_selected_tests_and_discards_private_inputs(self):
        test = self.repo / "test_user.py"
        test.write_text(
            "from sample import identity\n"
            "def test_good(): assert identity('private-example')\n"
            "def test_fail(): assert False\n"
        )
        self.commit("def identity(word): return word\n")
        self.commit("def identity(word): return str(word)\n")
        cmd = ["challenge", "--git", "HEAD^", "HEAD", "--call", "sample.py:identity"]
        self.assertIn("Selected tests must pass", self.run_cli(*cmd, "--pytest", ".", expected=2))
        result = self.run_cli(*cmd, "--pytest", "test_user.py::test_good", "--budget", "8")
        self.assertEqual(result["trace"]["examples"], 1)
        self.assertNotIn("private-example", json.dumps(result))

    @unittest.skipUnless(find_spec("pytest"), "requires pytest")
    def test_review_traces_variadic_calls_and_exports_typed_records(self):
        (self.repo / "test_api.py").write_text(
            "from sample import grid\ndef test_positive(): assert grid(6, 9).n == 6\n"
        )
        for delta in (0, 1):
            self.commit(
                "from collections import namedtuple\n"
                "Row = namedtuple('Row', 'n')\n"
                "def grid(*args, **options):\n"
                f"    return Row({delta} if args == (0, 0) else args[0])\n"
            )
        result = self.run_cli("challenge", "--git", "HEAD^", "HEAD", "--pytest", ".")
        self.assertEqual(result["arguments"], [0, 0])
        test = self.repo / "test_grid_review.py"
        with contextlib.redirect_stdout(io.StringIO()):
            for answers in ([""], ["1", ""], ["99"]):
                with patch("builtins.input", side_effect=answers):
                    self.assertIsNone(describe(result, review=True))
            self.assertFalse(test.exists())
            with patch("builtins.input", side_effect=["2", "y"]):
                replay = describe(result, review=True)
        self.assertEqual(replay[-1], test.name)
        recorded = self.run_cli(*replay[1:])
        self.assertEqual(recorded["test"]["versions_checked"], 2)
        self.assertTrue(test.exists())

    @unittest.skipUnless(find_spec("pytest"), "requires pytest")
    def test_infers_public_wrapper_from_method_and_reports_the_inference(self):
        (self.repo / "test_price.py").write_text(
            "from sample import Price\ndef test_value(): assert Price().read('+3') == 3\n"
        )
        for check in (False, True):
            self.commit(
                "class Price:\n"
                "    def read(self, text):\n"
                f"        if {check} and text.startswith('++'): raise ValueError\n"
                "        return int(text.lstrip('+'))\n"
                "def parse_price(text):\n"
                "    reader = Price()\n"
                "    return reader.read(text)\n"
            )
        result = self.run_cli(
            "challenge", "--git", "HEAD^", "HEAD", "--pytest", "test_price.py", "--budget", "24"
        )
        self.assertEqual(result["call"], "sample.py:parse_price")
        self.assertEqual(result["trace"]["forwarded"], 1)
        self.assertEqual(result["arguments"], ["++3"])

    def test_two_green_repairs_one_review_and_a_clean_recovery(self):
        self.commit("def rate(x): return 0\n")
        spec = {
            "version": 1,
            "goal": "Return the rate",
            "paths": ["sample.py"],
            "checks": {
                "positive": ["{python}", "-c", "from sample import rate; assert rate(2)==2"]
            },
        }
        state = self.repo / ".mosaic"
        positive = {"sample.py": "def rate(x): return x\n"}
        absolute = {"sample.py": "def rate(x): return abs(x)\n"}
        with Ledger(state, self.repo, spec) as ledger:
            ledger.record("one", "attempt", positive)
            ledger.record("two", "attempt", absolute)
            _, folder = recover(ledger, budget=0)
        before = (folder / "report.json").read_bytes()
        candidate = self.run_cli("challenge", "--input", "[-1]")
        self.assertEqual(candidate["basis"], "passing_programs")
        self.assertEqual(candidate["cost"]["tests"], 2)
        choice = next(c for c in candidate["choices"] if c["result"]["returns"] == 1)
        dest = self.root / "review"
        result = self.run_cli(*candidate["replay"][1:], "--accept", choice["id"], "--to", str(dest))
        self.assertEqual(result["accepted"], choice["id"])
        with Ledger(dest) as revised:
            corrected, r = recover(revised, budget=0, reuse=True)
            self.assertEqual(corrected["tree"], digest(absolute))
            self.assertEqual(len(corrected["names"]), 2)
            self.assertTrue(audit(revised, r / "report.json")["consistent"])
        self.assertEqual((folder / "report.json").read_bytes(), before)
        with Ledger(state) as ledger:
            self.assertTrue(audit(ledger, folder / "report.json")["consistent"])
            ledger.record("another", "late", positive)
        with patch("mosaic.challenge.run", side_effect=AssertionError("stale probe")):
            self.assertIn("superseded", self.run_cli(*candidate["replay"][1:], expected=2))

    def test_discover_a_second_pass_without_relabeling_it_as_a_submission(self):
        self.commit("def rate(x): return x * 0 if x >= 0 else -10\n")
        spec = {
            "version": 1,
            "goal": "Return the rate",
            "paths": ["sample.py"],
            "checks": {
                "positive": ["{python}", "-c", "from sample import rate; assert rate(2)==4"]
            },
        }
        original = {"sample.py": "def rate(x): return x * 2 if x >= 0 else -10\n"}
        rejected = {"sample.py": "def rate(x): return x * 0 if x >= 0 else -20\n"}
        combined = {"sample.py": "def rate(x): return x * 2 if x >= 0 else -20\n"}
        state = self.repo / ".mosaic"
        with Ledger(state, self.repo, spec) as log:
            log.record("positive", "one", original)
            log.record("negative", "two", rejected)
            report, folder = recover(log, budget=0)
        self.assertEqual(report["status"], "selected")
        item = self.run_cli("challenge", "--explore", "1", "--input", "[-1]")
        self.assertEqual(item["basis"], "passing_programs")
        self.assertEqual(item["versions"], [digest(original), digest(combined)])
        self.assertEqual(len(item["exploration"]), 1)
        self.assertEqual(item["exploration"][0]["changes"][0]["line"], 1)
        self.assertEqual(item["cost"]["tests"], 3)
        choice = next(c for c in item["choices"] if c["result"] == {"returns": -20})
        dest = self.root / "extended"
        accepted = self.run_cli(*item["replay"][1:], "--accept", choice["id"], "--to", str(dest))
        reviewed = accepted["extension"]["reviewed"]
        self.assertEqual(reviewed["tree"], digest(combined))
        self.assertEqual(reviewed["commands"], 4)
        raw = Path(reviewed["path"]).read_bytes()
        with Ledger(dest) as child:
            self.assertEqual(child.ws.apply(raw), combined)
            self.assertEqual(len(reviewed["measurements"]), 2)
            for event in reviewed["measurements"]:
                recorded = child.evidence(reviewed["tree"], reviewed["fingerprint"], event)
                self.assertEqual(recorded["passed"], child.ws.target)
            self.assertEqual(digest(raw), reviewed["patch_sha256"])
            self.assertEqual(len(child.snapshots()), 2)
            self.assertNotIn(digest(combined), {s["tree"] for s in child.snapshots()})
        with Ledger(state) as log:
            self.assertTrue(audit(log, folder / "report.json")["consistent"])
            self.assertEqual(len(log.snapshots()), 2)
        self.assertFalse((self.repo / "reviewed.patch").exists())

    def test_exploration_requires_a_recovery_and_bounded_trials(self):
        self.commit("def rate(x): return x\n")
        self.commit("def rate(x): return x+1\n")
        for n in ("1", "33", "-1"):
            self.assertIn(
                "explore",
                self.run_cli("challenge", "--git", "HEAD^", "HEAD", "--explore", n, expected=2),
            )

    def test_one_winner_can_only_show_a_change_from_the_base(self):
        self.commit("def two(x): return 0\n")
        spec = {
            "version": 1,
            "goal": "Double the number",
            "paths": ["sample.py"],
            "checks": {"basic": ["{python}", "-c", "from sample import two; assert two(2)==4"]},
        }
        with Ledger(self.repo / ".mosaic", self.repo, spec) as log:
            log.record("one", "answer", {"sample.py": "def two(x): return 2*x\n"})
            recover(log, budget=0)
        rec = self.run_cli("challenge", "--input", "[3]")
        self.assertEqual(rec["basis"], "change_from_failing_base")
        self.assertEqual(rec["choices"][0]["result"], {"returns": 6})
        self.assertEqual(rec["choices"][1]["result"], {"returns": 0})

    def test_unavailable_and_disagreeing_processes_do_not_become_answers(self):
        self.commit("def f(x):return set()\n")
        self.commit("def f(x):return [1]\n")
        cmd = ["challenge", "--git", "HEAD^", "HEAD", "--input", "[1]"]
        rec = self.run_cli(*cmd, expected=2)
        self.assertEqual(rec["status"], "inconclusive")
        self.assertNotIn("choices", rec)
        self.assertEqual(rec["observations"]["unavailable"], 1)
        self.commit("import os\ndef f(x):return os.getpid()\n")
        rec = self.run_cli(*cmd, expected=2)
        self.assertEqual(rec["observations"]["unstable"], 1)
        self.assertNotIn("choices", rec)

    def test_equivalent_changes_are_not_a_proof_of_correctness(self):
        self.commit("def f(x): return x+1\n")
        self.commit("def f(x): return 1+x\n")
        cmd = ["challenge", "--git", "HEAD^", "HEAD"]
        rec = self.run_cli(*cmd, "--input", "[4]")
        self.assertEqual(rec["status"], "no_difference")
        with patch("mosaic.challenge.run", side_effect=AssertionError("invalid input")):
            for args in (["--budget", "-1"], ["--input", "{}"], ["--test", "test_x.py"]):
                self.assertIsInstance(self.run_cli(*cmd, *args, expected=2), str)

    def test_dictionary_order_is_preserved_through_a_focused_replay(self):
        self.commit("def f(d): return next(iter(d))\n")
        self.commit("def f(d): return 'z'\n")
        cmd = ["challenge", "--git", "HEAD^", "HEAD", "--input"]
        equal = self.run_cli(*cmd, '[{"z":1,"a":2}]')
        self.assertEqual(equal["status"], "no_difference")
        result = self.run_cli(*cmd, '[{"a":2,"z":1}]')
        self.assertEqual(result["status"], "difference")
        self.assertEqual(result["choices"][0]["result"], {"returns": "a"})
        self.assertEqual(self.run_cli(*result["replay"][1:])["choices"], result["choices"])

    def test_explicit_type_annotation_blocks_automatic_wrong_type_example(self):
        self.commit("def f(i: int):return int(i)\n")
        self.commit("def f(i: int):return i\n")
        item = self.run_cli("challenge", "--git", "HEAD^", "HEAD", "--budget", "48")
        self.assertEqual(item["status"], "no_difference")
