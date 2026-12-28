import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from mosaic.adapters import _mini, import_trace
from mosaic.audit import audit
from mosaic.cli import main
from mosaic.control import certify
from mosaic.edits import Space
from mosaic.engine import recover, solve
from mosaic.experience import distill
from mosaic.extension import extend
from mosaic.fragments import overlays
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

BASE = {"a": "0\n", "b": "0\n", "c": "3\n"}
SPEC = {
    "version": 1,
    "goal": "restore both values",
    "paths": sorted(BASE),
    "probe": {"argv": ["{python}", "check.py"], "names": ["a", "b", "c"]},
}
CHECK = """import json
from pathlib import Path
print(json.dumps({k:Path(k).read_text()==str(i)+'\\n' for i,k in enumerate('abc',1)}))
"""
GATE = {
    "version": 1,
    "goal": "independent",
    "paths": sorted(BASE),
    "checks": {
        "bytes": [
            "{python}",
            "-c",
            (
                "import pathlib;raise SystemExit(b''.join(pathlib.Path(k).read_bytes() "
                "for k in 'cba')!=b'3\\n2\\n1\\n')"
            ),
        ]
    },
}


def pair(command, output, key="key", code=0):
    return [
        {"role": "assistant", "extra": {"actions": [{"command": command, "tool_call_id": key}]}},
        {
            "role": "tool",
            "tool_call_id": key,
            "extra": {"returncode": code, "raw_output": output},
        },
    ]


class CapturedFiles(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        git(self.root, "init", "-q")
        for name, text in {**BASE, "check.py": CHECK}.items():
            (self.root / name).write_text(text)
        git(self.root, "add", ".")
        git(
            self.root,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "base",
        )
        self.log = self.open("source")
        self.ws = self.log.ws

    def open(self, name):
        return self.enterContext(Ledger(self.root / name, self.root, SPEC))

    def diff(self, key, value):
        path = self.root / key
        path.write_text(value)
        try:
            return git(self.root, "diff", "HEAD", "--", key).decode()
        finally:
            path.write_text(BASE[key])

    def submit(self, name, messages, final=None, **kwargs):
        trace = {"messages": messages, "info": {}}
        if final:
            trace["info"]["submission"] = self.ws.patch(BASE | final).decode()
        path = self.root / (name + ".json")
        path.write_text(json.dumps(trace))
        return import_trace(self.log, name, path, **kwargs)

    def test_reconstruct_and_certify(self):
        # The complete observation has a broken rewrite at the same site as the partial one.
        messages = pair("git diff HEAD -- a", self.diff("a", "1\n"))
        terminal = {"a": "9\n", "b": "2\n"}
        result = self.submit("red", messages, terminal, fragments=True, usd=1.75)
        self.assertEqual((result["accepted"], result["fragments"]), (1, 1))
        part, whole = self.log.snapshots()
        self.assertEqual(self.log.observation(part), {"a": "1\n"})
        with self.assertRaisesRegex(ValueError, "editable paths"):
            self.log.tree(part["tree"])
        no, folder = recover(self.log, budget=0)
        self.assertEqual(no["status"], "budget")
        self.assertEqual([r["tree"] for r in no["trace"]], [digest(BASE), whole["tree"]])
        self.assertEqual(distill(self.log, folder / "report.json")["source"], digest(BASE))
        child = self.root / "child"
        extend(self.log, folder / "report.json", {"more": ["{python}", "-c", "pass"]}, child)
        with Ledger(child) as richer:
            self.assertEqual(richer.snapshots(), self.log.snapshots())
            self.assertEqual(richer.observation(part), {"a": "1\n"})
        yes, folder = recover(self.log, budget=1, reuse=True)
        self.assertEqual(yes["status"], "recovered")
        self.assertTrue(yes["new_over_failed_pool"])
        self.assertFalse(yes["cross_run_required"])
        self.assertEqual(yes["attempts"], 1)
        self.assertEqual(yes["cost"]["fragment_queries"], 1)
        self.assertEqual(yes["cost"]["total_agent_usd"], 1.75)
        self.assertEqual(yes["trace"][-1]["decision"]["arm"], "fragment")
        self.assertEqual(self.log.tree(yes["tree"]), {"a": "1\n", "b": "2\n", "c": "3\n"})
        receipt = certify(self.log, folder / "report.json", GATE)
        self.assertTrue(receipt["new_over_failed_pool"])
        self.assertEqual([r["tree"] for r in receipt["inputs"]], [whole["tree"]])
        self.assertEqual(git(self.root, "diff"), b"")
        with self.log.db:
            self.log.db.execute("DELETE FROM meta WHERE key=?", (f"fragment:{part['seq']}",))
        with self.assertRaisesRegex(ValueError, "origin"):
            audit(self.log, folder / "report.json")

    def command(self, *argv, exit_code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--state", str(self.log.state), *map(str, argv)]), exit_code)
        return json.loads(out.getvalue())

    def test_cli_observed_files_do_not_count_as_passing_inputs(self):
        first = self.root / "red.patch"
        second = self.root / "blue.patch"
        both = self.root / "both.patch"
        first.write_text(self.diff("a", "1\n"))
        second.write_text(self.diff("b", "2\n"))
        both.write_bytes(first.read_bytes() + second.read_bytes())
        gate = self.root / "gate.json"
        gate.write_text(json.dumps(GATE))

        # Both fragments would match a fully observed program if the
        # missing files were filled in from the base. The latter even passes.
        red = self.command("snapshot", "red", "--patch", first)
        blue = self.command("snapshot", "blue", "--patch", second)
        partial = self.command("snapshot", "copy", "--patch", first, "--fragment")
        pair = self.command("snapshot", "both", "--patch", both, "--fragment")
        self.assertNotEqual(partial, red)
        miss = self.command("recover", "--budget", "0", exit_code=1)
        self.assertEqual(miss["status"], "budget")
        receipt = self.command("recover", "--budget", "1", "--reuse", "--no-reduce")
        self.assertEqual((receipt["status"], receipt["attempts"]), ("recovered", 1))
        path = Path(receipt["directory"]) / "report.json"
        summary = self.command("audit", path)
        self.assertTrue(summary["decision_replay"])
        report = json.loads(path.read_bytes())
        self.assertNotEqual(report["tree"], pair["tree"])
        self.assertEqual([t["role"] for t in report["trace"]], ["base", "input", "input", "search"])
        self.assertEqual(
            sorted(report["donors"].values()), [["blue", "both"], ["both", "copy", "red"]]
        )
        self.assertFalse(report["cross_run_required"])
        proof = self.command("certify", path, "--gate", gate)
        self.assertEqual(proof["contributors"], summary["contributors"])
        self.assertEqual(
            proof["contributors"],
            {"by_run": {"both": list(report["donors"])}, "minimum_cardinality": True},
        )
        self.assertTrue(proof["new_over_failed_pool"])
        self.assertEqual({c["tree"] for c in proof["inputs"]}, {red["tree"], blue["tree"]})
        self.assertTrue(all(c["passed"] is False for c in proof["inputs"]))

        self.command("snapshot", "new-copy", "--patch", first, "--fragment")
        self.assertTrue(self.command("audit", path)["consistent"])
        with self.assertRaisesRegex(ValueError, "pool changed"):
            certify(self.log, path, GATE)
        self.command("snapshot", "complete", "--patch", both)
        selected = self.command("recover", "--budget", "0", "--reuse")
        self.assertEqual(selected["status"], "selected")
        path = Path(selected["directory"]) / "report.json"
        self.assertFalse(self.command("certify", path, "--gate", gate)["new_over_failed_pool"])

    def test_manual_patch_and_corrupt_object_ids(self):
        indexed = self.diff("a", "1\n")
        path = self.root / "suggestion.patch"
        path.write_text(indexed)
        self.command("snapshot", "bot", "--fragment", "--patch", path)
        (snap,) = self.log.snapshots()
        self.assertEqual(self.log.observation(snap), {"a": "1\n"})
        self.assertEqual(snap["fragment"]["patch"], digest(path.read_bytes()))
        corrupt = indexed.replace("+1\n", "+7\n")
        unindexed = self.ws.patch(BASE | {"a": "7\n"}).decode()
        self.assertNotEqual(indexed, corrupt)
        for text in [corrupt, unindexed]:
            with self.assertRaisesRegex(ValueError, "no applicable"):
                self.submit("bad", pair("git diff a", text), fragments=True)
        self.assertEqual(self.log.snapshots(), [snap])
        self.assertFalse(self.log.runs())

    def test_peers_exchange_only_observed_files(self):
        for k, value in (("a", "1\n"), ("b", "2\n")):
            item = pair("git diff " + k, self.diff(k, value))
            self.submit(k, item, fragments=True)
        bundle = self.log.export()
        other = self.open("peer")
        self.assertEqual(bundle["content"]["version"], 2)
        self.assertEqual(sum(map(len, bundle["content"]["trees"].values())), 2)
        for damage in ("downgrade", "scope", "terminal", "forged"):
            changed = copy.deepcopy(bundle["content"])
            last = changed["snapshots"][-1]
            if damage == "downgrade":
                changed["version"] = 1
            elif damage == "scope":
                last["fragment"]["paths"].append("a")
            elif damage == "terminal":
                last["label"] = "terminal"
            else:
                del last["fragment"]
            with self.assertRaises(ValueError):
                other.ingest({"content": changed, "digest": digest(changed)}, "bad")
            self.assertEqual(other.snapshots(), [])
        other.ingest(bundle, "p")
        report, folder = recover(other, budget=1)
        self.assertEqual(report["status"], "recovered")
        self.assertEqual(report["attempts"], 1)
        self.assertTrue(report["cross_run_required"])
        self.assertFalse(report["new_over_failed_pool"])  # no complete input
        self.assertEqual(sorted(report["donors"].values()), [["p/a"], ["p/b"]])
        self.assertTrue(audit(other, folder / "report.json")["decision_replay"])
        self.assertEqual(other.export()["content"]["trees"], bundle["content"]["trees"])

    def test_only_successful_unambiguous_literal_calls(self):
        delta = self.diff("a", "1\n")
        messages = []
        for i, cmd in enumerate(
            [
                "git diff -- a",
                "git diff a | head",
                "git diff -- z",
                "git log a",
                "git diff b",
                "git diff a\necho",
                "git diff a",
                "git diff -- a; ls",
                "git diff -- ../a",
                "git diff -- a a",
            ]
        ):
            messages += pair(cmd, delta, str(i), int(i == 6))
        messages += pair("git diff a", delta, "dup") * 2
        messages += pair("git diff b", delta, "dup2")
        messages += messages[-1:]
        events, _ = _mini({"messages": messages, "info": {}}, BASE)
        self.assertEqual(events, [])
        result = self.submit("test", messages, {"b": "2\n"}, fragments=True)
        self.assertEqual(result["fragments"], 2)
        self.assertEqual(result["accepted"], 1)
        self.assertEqual([x["label"] for x in result["rejected"]], ["diff-9"])
        self.assertEqual(
            [s["label"] for s in self.log.snapshots()], ["diff-1", "diff-19", "terminal"]
        )
        self.assertEqual(self.submit("original", messages, {"b": "2\n"})["accepted"], 1)
        with self.assertRaises(ValueError):
            self.submit("none", pair("git diff b", delta), fragments=True)
        self.assertNotIn("none", [r["run"] for r in self.log.runs()])


class ProjectionTests(unittest.TestCase):
    def test_deletion_conflict_and_dependency(self):
        s = Space(BASE, [BASE | {"a": "bad\n", "b": "2\n"}], {"a": ["b"]}, fragments=[{"a": None}])
        m, why = next(overlays(s, {0: 0, s.originals[0]: 2}))
        self.assertEqual(s.render(m), {"a": None, "b": "2\n", "c": "3\n"})
        self.assertEqual(why["parts"], s.fragments)
        self.assertFalse(s.valid(s.fragments[0]))
        for part in ({}, BASE, {"a": BASE["a"]}, {"missing": "1"}):
            with self.assertRaisesRegex(ValueError, "strict subset"):
                Space(BASE, [], fragments=[part])

    def test_incomplete_rows_cannot_supply_a_host(self):
        s = Space(BASE, [BASE | {"b": "2\n"}], fragments=[{"a": "1\n"}])

        def measure(tree, role):
            if role == "input":
                return {"passed": 2, "unknown": 4}
            return {"passed": 2 if tree["b"] == "2\n" else 0}

        plan = solve(s, list("abc"), measure, budget=1)
        self.assertEqual(plan["trace"][2]["decision"]["anchor"], 0)
        self.assertEqual(plan["attempts"], 1)
