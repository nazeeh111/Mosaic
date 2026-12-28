"""An earlier failure can guide a later search, never settle its verdict."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from test_engine import Project

from mosaic.audit import audit
from mosaic.cli import main
from mosaic.edits import Space
from mosaic.engine import recover, solve
from mosaic.experience import Memory, distill, preferences, receipt, signatures
from mosaic.workspace import canonical, digest, git


def code(*values, header=""):
    return {"numbers.py": header + "".join(f"{k} = {v}\n" for k, v in zip("xyzw", values))}


def example(header=""):
    return Space(
        code(0, 0, 1, 0, header=header),
        [code(*v, header=header) for v in [(1, 0, 1, 0), (0, 1, 1, 0), (0, 0, 0, 0)]],
    )


def lesson(s, values=(1, 3, 5, 9)):
    trace = [{"mask": m, "passed": v} for m, v in zip([0, *s.originals], values, strict=True)]
    return receipt(s, trace, digest(s.base), digest(trace))


class ExperienceTests(unittest.TestCase):
    def test_composes_without_a_single_passing_example(self):
        prior = lesson(example())
        s = example("# new version\n")
        calls = []

        def measure(tree, _):
            calls.append(tree)
            return {"passed": int(tree == code(1, 1, 0, 0, header="# new version\n"))}

        cold = solve(s, ["joint"], measure, budget=1)
        self.assertIsNone(cold["winner"])
        calls.clear()
        advice = preferences(s, [prior])
        hot = solve(s, ["joint"], measure, budget=1, preferences=advice)
        self.assertEqual(hot["winner"], s.full)
        self.assertEqual(len(calls), 5)
        self.assertEqual(hot["trace"][-1]["decision"]["arm"], "experience")
        self.assertTrue(all(r["passed"] == 0 for r in hot["trace"][:-1]))
        self.assertEqual(hot["first_hit"], 1)
        failed = solve(s, ["joint"], lambda *_: {"passed": 0}, preferences=advice, budget=1)
        self.assertIsNone(failed["winner"])
        self.assertEqual(failed["residual"]["scope"], "observed")
        self.assertEqual(failed["residual"]["missing"], ["joint"])

    def test_abstain_on_partial_mixed_or_contradictory_evidence(self):
        s = example()
        x, y, z = s.originals
        rows = [
            {"mask": 0, "passed": 1},
            {"mask": x, "passed": 3},
            {"mask": y, "passed": 5},
            {"mask": x | y, "passed": 1},
            {"mask": z, "passed": 3, "unknown": 4},
        ]
        result = receipt(s, rows, digest("t"), digest("r"))
        self.assertEqual(result["votes"], {})
        self.assertFalse(lesson(s, (1, 2, 4, 8))["votes"])
        self.assertNotIn("numbers.py", canonical(result))

    def test_reversed_orientation_and_no_self_training(self):
        original = example()
        prior = lesson(original)
        other = Space(code(1, 1, 1, 1), [code(0, 0, 0, 1)])
        x, y, z = sorted(other.items)
        self.assertEqual(preferences(other, [prior]), {x: [0, 1], y: [0, 1], z: [1, 0]})
        with self.assertRaisesRegex(ValueError, "source"):
            preferences(original, [prior])
        with self.assertRaisesRegex(ValueError, "repeated"):
            preferences(other, [prior, prior])
        altered = json.loads(canonical(prior))
        altered["votes"].clear()
        with self.assertRaisesRegex(ValueError, "damaged"):
            preferences(other, [altered])

    def test_unrelated_repeated_or_same_line_context(self):
        s = Space({"a": "x=1\nx=1\n"}, [{"a": "x=2\nx=1\n"}])
        self.assertFalse(list(signatures(s)))
        s = Space({"a": "one two\n"}, [{"a": "ONE TWO\n"}, {"a": "ONE two\n"}])
        a, b = s.originals
        rows = [{"mask": a, "passed": 3}, {"mask": b, "passed": 1}]
        self.assertFalse(receipt(s, rows, digest("t"), digest("r"))["votes"])
        self.assertFalse(preferences(s, [lesson(example())]))
        s = example("##\n")
        a = lesson(example())
        b = lesson(example("# older\n"), (15, 13, 11, 7))
        self.assertFalse(preferences(s, [a, b]))


class ExperienceWorkflow(Project):
    def command(self, state, *args):
        with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors:
            status = main(["--state", str(state), *map(str, args)])
        return status, output.getvalue(), errors.getvalue()

    def test_malformed_memory_is_rejected_before_search(self):
        folder = self.root / "preferences"
        folder.mkdir()
        bad = folder / ("0" * 64 + ".mosaic.json")
        bad.write_text('{"source":"' + "0" * 64 + '"}')
        with self.assertRaisesRegex(ValueError, "damaged"):
            Memory(folder, self.ws)
        self.assertIsNone(self.log.latest())
        with self.assertRaisesRegex(ValueError, "directory"):
            Memory(bad, self.ws)

    def test_cli_across_revisions_and_offline_replay(self):
        def stage(name, text, test):
            for filename, data in {**text, "check.py": test}.items():
                (self.repo / filename).write_text(data)
            git(self.repo, "add", "--", "numbers.py", "check.py")
            git(
                self.repo,
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@localhost",
                "commit",
                "-qm",
                name,
            )
            spec = {
                "version": 1,
                "paths": ["numbers.py"],
                "goal": "Repair the visible behavior.",
                "probe": {"names": ["x", "y", "z", "w"], "argv": ["{python}", "check.py"]},
            }
            ledger = self.create(self.root / name, spec)
            for i, mask in enumerate(text_space.originals):
                ledger.record(f"agent-{i}", "intermediate", text_space.render(mask))
            return ledger

        header = "import json\nfrom numbers import x,y,z,w\n"
        text_space = example()
        source = stage(
            "first",
            text_space.base,
            header + "print(json.dumps(dict(x=x==1,y=y==1,z=z==0,w=w==1)))\n",
        )
        folder_book = self.root / "memory"
        code_status, output, errors = self.command(
            source.state, "recover", "--budget", 0, "--memory", folder_book
        )
        self.assertEqual(code_status, 1, errors)
        summary = json.loads(output)
        self.assertTrue(summary["memory"]["saved"])
        folder = source.state / "results" / source.latest()
        old = source.report(source.latest())
        (item,) = folder_book.glob("*.mosaic.json")
        before = item.read_bytes()
        bank = Memory(folder_book, source.ws)
        self.assertFalse(bank.history)
        self.assertTrue(bank.finish(source, folder)["kept_first"])
        self.assertEqual(item.read_bytes(), before)
        report = folder / "report.json"
        self.assertIsNone(old["winner"])
        status, line, errors = self.command(source.state, "distill", report)
        self.assertEqual(status, 0, errors)
        self.assertEqual(len(line.splitlines()), 1)
        self.assertNotIn("numbers.py", line)
        self.assertEqual(len(json.loads(line)["votes"]), 3)
        self.assertEqual(json.loads(line), json.loads(before))
        book = self.root / "memory.jsonl"
        book.write_text(line)
        with self.assertRaises(ValueError):
            recover(source, experience=[json.loads(line)])
        text_space = example("# shifted\n")
        dest = stage(
            "second",
            text_space.base,
            header + "print(json.dumps(dict.fromkeys('xyzw', (x,y,z)==(1,1,0))))\n",
        )
        status, line, err = self.command(dest.state, "recover", "--experience", book, "--budget", 1)
        self.assertEqual(status, 0, err)
        summary = json.loads(line)
        self.assertTrue(summary["new_over_failed_pool"])
        self.assertEqual(summary["cost"]["recovery_model_calls"], 0)
        self.assertEqual(summary["cost"]["experience_queries"], 1)
        self.assertEqual(
            dest.ws.apply((dest.state / "results" / dest.latest() / "solution.patch").read_bytes()),
            code(1, 1, 0, 0, header="# shifted\n"),
        )
        status, cold, err = self.command(
            dest.state, "recover", "--memory", folder_book, "--budget", 1
        )
        self.assertEqual(status, 0, err)
        self.assertEqual(json.loads(cold)["memory"], {"prior_sources": 1, "saved": False})
        self.assertEqual(before, item.read_bytes())
        book.write_text("unavailable\n")
        latest = dest.state / "results" / dest.latest() / "report.json"
        self.assertTrue(audit(dest, latest)["decision_replay"])
        with self.assertRaisesRegex(ValueError, "unresolved"):
            distill(dest, latest)
        with (
            patch.object(source, "disputed", return_value=True),
            self.assertRaisesRegex(ValueError, "current"),
        ):
            distill(source, report)
        self.assertEqual((self.repo / "numbers.py").read_text(), text_space.base["numbers.py"])


class MemoryReview(Project):
    def test_smaller_retry_does_not_teach_from_a_known_solution(self):
        from test_engine import tree

        from mosaic.engine import verify

        for earlier in (True, False):
            state = self.root / ("earlier" if earlier else "later")
            log = self.create(state, self.ws.spec)
            log.record("left", "input", tree(1))
            log.record("right", "input", tree(0, 2))
            if earlier:
                answer, _ = recover(log, budget=1)
                self.assertEqual(answer["status"], "recovered")
            result, folder = recover(log, budget=0)
            self.assertEqual(result["status"], "budget")
            if not earlier:
                self.assertTrue(verify(log, tree(1, 2))["passed"])
            with self.assertRaises(ValueError):
                distill(log, folder / "report.json")
            self.assertTrue(audit(log, folder / "report.json")["consistent"])
            memory = Memory(self.root / "book", log.ws)
            self.assertTrue(memory.finish(log, folder)["known_solution"])
            self.assertFalse(memory.folder.exists())

    def test_two_writers_do_not_overfill_memory(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from types import SimpleNamespace

        path = self.root / "book"
        path.mkdir()
        records = [lesson(example(f"# prior-{i}\n")) for i in range(2)]
        prior = lesson(example("# starter\n"))
        space = max(len(canonical(row).encode()) for row in records) + 10
        seed = path / (prior["source"] + ".mosaic.json")
        original = canonical(prior).ljust(4_000_000 - space)
        seed.write_text(original)
        barrier = Barrier(2)

        def simulated_log(row):
            return SimpleNamespace(
                ws=SimpleNamespace(base=row.base, key=digest(row.base)),
                report=lambda _: {"status": "budget", "residual": {"missing": ["one"]}},
            )

        pairs = [(simulated_log(example(f"# prior-{i}\n")), row) for i, row in enumerate(records)]
        authors = [Memory(path, log.ws) for log, _ in pairs]

        def derive(log, _path):
            barrier.wait(timeout=10)
            return next(r for l, r in pairs if l is log)

        def finish(i):
            return authors[i].finish(pairs[i][0], self.root)

        with patch("mosaic.experience.distill", side_effect=derive), ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(finish, range(2)))
        self.assertEqual(sum(r["saved"] for r in outcomes), 1)
        self.assertEqual(sum(bool(r.get("full")) for r in outcomes), 1)
        self.assertEqual(len(Memory(path, self.ws).history), 2)
        self.assertEqual(seed.read_text(), original)
