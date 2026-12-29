"""Check identity, worktree boundaries, cost and countersignatures of shared commands."""

import copy
import json
from unittest.mock import patch

from test_engine import Project

from mosaic.audit import audit
from mosaic.control import certify, reproduce
from mosaic.engine import recover
from mosaic.execution import capture, evaluate
from mosaic.ledger import Ledger
from mosaic.worker_mcp import _context
from mosaic.workspace import canonical, digest, validate_spec


def check(expr):
    return [
        "{python}",
        "-IB",
        "-c",
        "from pathlib import Path as P\nraise SystemExit(0 if " + expr + " else 1)",
    ]


A = "P('a').is_file() and P('a').read_bytes()==b'A'"
B = "P('b').is_file() and P('b').read_bytes()==b'B'"
TASK = {
    "version": 1,
    "goal": "Each part alone and both together",
    "paths": ["a", "b"],
    "checks": {
        "one": check(A + " and not P('b').exists()"),
        "two": check(B + " and not P('a').exists()"),
        "both": check(A + " and " + B),
    },
    "defer": ["both"],
    "isolate": {"one": ["a"], "two": ["b"]},
}


def seed(log):
    log.record("first", "partial", {"a": "A", "b": None})
    log.record("second", "partial", {"a": None, "b": "B"})


class IsolationTests(Project):
    def test_contract_requires_integration_and_real_scopes(self):
        for isolated in (
            {},
            ["one"],
            {"one": []},
            {"missing": ["b"]},
            {"one": ["c"]},
            {"one": ["a", "a"]},
            {"one": ["a", "b"]},
            {"one": [[]]},
            {"one": ["a"], "both": ["a"], "two": ["b"]},
        ):
            with self.subTest(scope=isolated), self.assertRaises(ValueError):
                validate_spec({**TASK, "isolate": isolated})
        self.assertEqual(validate_spec(TASK), ["both", "one", "two"])

    def test_same_observations_fewer_commands_fresh_confirmations_and_audit(self):
        reports = []
        for reuse in (False, True):
            log = self.create(self.root / str(reuse), TASK)
            seed(log)
            report, folder = recover(log, budget=1, reuse=reuse)
            self.assertTrue(audit(log, folder / "report.json")["consistent"])
            self.assertEqual(report["status"], "recovered")
            self.assertEqual(
                log.ws.apply((folder / "solution.patch").read_bytes()), {"a": "A", "b": "B"}
            )
            for event in report["confirmations"]:
                raw = log.evidence(event["tree"], report["fingerprint"], event)
                self.assertEqual(len(raw["commands"]), 3)
                self.assertNotIn("shared", raw)
            self.assertEqual(report["cost"]["shared_checks"], 4 if reuse else 0)
            self.assertEqual(report["cost"]["test_processes"], 12 if reuse else 16)
            reports.append([(r["tree"], r["checks"], r["unknown"]) for r in report["trace"]])
        self.assertEqual(*reports)
        last = report["trace"][-1]
        self.assertEqual(set(last["shared"]), {"one", "two"})
        self.assertNotEqual(last["shared"]["one"]["tree"], last["shared"]["two"]["tree"])
        self.assertEqual(report["cost"]["cache_hits"], 0)
        # Bind links to the actual check, including at whole-row cache reuse.
        replay, other = recover(log, budget=1, reuse=True)
        self.assertTrue(audit(log, other / "report.json")["consistent"])
        self.assertGreater(replay["cost"]["cache_hits"], 0)
        self.assertEqual(replay["cost"]["shared_checks"], 0)
        for field in ("shared", "count", "scope"):
            altered = copy.deepcopy(report)
            if field == "shared":
                altered["trace"][-1]["shared"].pop("one")
            elif field == "count":
                altered["cost"]["shared_checks"] = 0
            else:
                altered["isolate"]["one"] = ["b"]
            target = folder.parent / digest(altered)[:20]
            target.mkdir()
            (target / "report.json").write_text(canonical(altered))
            (target / "solution.patch").write_bytes((folder / "solution.patch").read_bytes())
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit(log, target / "report.json")
        first = last["shared"]["one"]
        with log.db:
            log.db.execute("DELETE FROM evidence WHERE seq=?", (first["evidence"],))
        with self.assertRaisesRegex(ValueError, "missing evidence"):
            audit(log, folder / "report.json")
        with self.assertRaisesRegex(ValueError, "missing evidence"):
            log.evidence(last["tree"], report["fingerprint"], last)

    def test_integrated_failure_blocks_join_and_handoff_replays(self):
        spec = copy.deepcopy(TASK)
        spec["checks"]["both"] = check("not (" + A + " and " + B + ")")
        log = self.create(self.root / "fail", spec)
        seed(log)
        report, folder = recover(log, budget=4, reuse=True, repeat=1)
        self.assertEqual(report["status"], "exhausted")
        self.assertIsNone(report["winner"])
        self.assertEqual(len(report["residual"]["preserve"]), 2)
        self.assertTrue(audit(log, folder / "report.json")["consistent"])
        self.assertTrue(reproduce(log, folder / "next.json"))
        self.assertFalse((folder / "solution.patch").exists())

    def test_unlisted_path_comes_from_base_even_when_deleted(self):
        spec = {
            "version": 1,
            "goal": "keep the base source",
            "paths": ["code_under_test.py", "a"],
            "checks": {
                "new": check(A + " and P('code_under_test.py').exists()"),
                "joint": check("not P('code_under_test.py').exists()"),
            },
            "isolate": {"new": ["a"]},
        }
        log = self.create(self.root / "delete", spec)
        both = {"a": "A", "code_under_test.py": None}
        self.assertEqual(evaluate(log.ws, both)["passed"], 3)
        plain = self.create(self.root / "plain", {k: v for k, v in spec.items() if k != "isolate"})
        self.assertNotEqual(plain.ws.key, log.ws.key)
        self.assertFalse(evaluate(plain.ws, both)["checks"]["new"])

    def test_incorrect_source_same_verdict_and_cycles_are_rejected(self):
        log = self.create(self.root / "forgery", TASK)
        ws = log.ws
        fp = ws.fingerprint()
        base = ws.base
        observed = evaluate(ws, base)
        seq = log.measure(base, fp, observed)
        link = {"tree": digest(base), "evidence": seq, "record_digest": digest(observed)}
        tree = {"a": "other", "b": "B"}
        for wrong in (link, {**link, "evidence": True}, {**link, "evidence": 9999}):
            altered = {**observed, "commands": [], "shared": {"one": wrong}}
            event = {"evidence": log.measure(tree, fp, altered), "record_digest": digest(altered)}
            with self.assertRaises(ValueError):
                log.evidence(digest(tree), fp, event)

    def test_scoped_rejection_keeps_its_scope_on_promotion(self):
        log = self.create(self.root / "initial", TASK)
        seed(log)
        report, folder = recover(log, budget=1, reuse=True)
        gate = {
            **TASK,
            "checks": {"one": check("P('a').exists() and P('b').exists()"), "full": check("True")},
            "isolate": {"one": ["a"]},
            "defer": [],
        }
        child = self.root / "extended"
        result = certify(log, folder / "report.json", gate, refine_to=child)
        self.assertFalse(result["passed"])
        with Ledger(child) as next_log:
            self.assertEqual(next_log.ws.spec["isolate"]["gate/one"], ["a"])
            candidate = next_log.tree(report["tree"])
            self.assertFalse(evaluate(next_log.ws, candidate)["checks"]["gate/one"])
            outcome, new = recover(next_log, budget=3, reuse=True, repeat=1)
            self.assertIsNone(outcome["winner"])
            self.assertTrue(audit(next_log, new / "report.json")["consistent"])

    def test_changed_local_answer_on_different_program_stops_diagnosis(self):
        flag = self.root / "stateful"
        spec = {
            **TASK,
            "defer": [],
            "checks": {
                "one": check(f"P('a').exists() and P({str(flag)!r}).exists()"),
                "joint": check("P('b').exists()"),
            },
            "isolate": {"one": ["a"]},
        }
        log = self.create(self.root / "contradiction", spec)
        first = log.record("one", "v", {"a": "A", "b": "B"})
        prior, old = recover(log, budget=0, reuse=True, repeat=1)
        self.assertIsNone(prior["winner"])
        self.assertEqual(json.loads((old / "next.json").read_bytes())["isolate"], spec["isolate"])
        flag.touch()
        second = log.record("two", "v", {"a": "A", "b": None})
        current, folder = recover(log, budget=4, reuse=True, repeat=1)
        self.assertIn(current["status"], ("inconclusive", "unstable"))
        self.assertFalse((folder / "next.json").exists())
        self.assertFalse((folder / "solution.patch").exists())
        tasks = json.loads((folder / "recheck.json").read_bytes())["programs"]
        self.assertTrue({first, second} <= {r["tree"] for r in tasks})
        self.assertTrue(audit(log, folder / "report.json")["consistent"])
        self.assertTrue(audit(log, old / "report.json")["consistent"])
        self.assertTrue(log.disputed(prior))
        self.assertEqual(evaluate(log.ws, log.tree(first))["passed"], log.ws.target)

    def test_no_partial_execution_can_be_a_fresh_confirmation(self):
        log = self.create(self.root / "confirm", TASK)
        seed(log)
        report, folder = recover(log, budget=1, reuse=True, repeat=1)
        last = report["trace"][-1]
        tree = log.tree(last["tree"])
        self.assertEqual(last["decision"]["arm"], "join")
        source = log.evidence(last["tree"], report["fingerprint"], last)
        cache = {
            (n, digest({p: tree[p] for p in TASK["isolate"][n]})): (source["checks"][n], r)
            for n, r in source["shared"].items()
        }
        partial = evaluate(log.ws, tree, lazy=True, scopes=cache)
        self.assertEqual([r["check"] for r in partial["commands"]], ["both"])
        event = report["confirmations"][0]
        old = log.evidence(last["tree"], report["fingerprint"], event)
        seq = log.measure(tree, report["fingerprint"], partial)
        event.update(
            role="search",
            duration=partial["elapsed"],
            evidence=seq,
            record_digest=digest(partial),
            shared=partial["shared"],
        )
        report["cost"]["test_processes"] -= len(old["commands"]) - 1
        report["cost"]["test_wall_seconds"] += partial["elapsed"] - old["elapsed"]
        fake = folder.parent / digest(report)[:20]
        fake.mkdir()
        (fake / "report.json").write_text(canonical(report))
        (fake / "solution.patch").write_bytes((folder / "solution.patch").read_bytes())
        with self.assertRaisesRegex(ValueError, "confirmation"):
            audit(log, fake / "report.json")

    def test_worker_receives_the_exact_test_scope(self):
        log = self.create(self.root / "worker", TASK)
        result = capture(
            log,
            "worker",
            [
                "{python}",
                "-IB",
                "-c",
                "import json,os; print(json.loads(os.environ['MOSAIC_TASK'])['isolate'])",
            ],
        )
        self.assertEqual(result["exit"], 0)
        self.assertEqual(result["stdout_tail_digest"], digest(str(TASK["isolate"]) + "\n"))
        with patch.dict(
            "os.environ",
            MOSAIC_ROOT=".",
            MOSAIC_TASK=json.dumps(
                {
                    "checks": log.ws.names,
                    "goal": TASK["goal"],
                    "requires": {},
                    "paths": TASK["paths"],
                    "isolate": TASK["isolate"],
                    "extra": "private",
                }
            ),
        ):
            view = _context()
        self.assertEqual(view["isolate"], TASK["isolate"])
        self.assertNotIn("extra", view)

    def test_gate_disagreement_across_different_programs_is_inconclusive(self):
        log = self.create(self.root / "delayed", TASK)
        seed(log)
        _, folder = recover(log, budget=1, reuse=True, repeat=1)
        flag = self.root / "flag"
        cmd = [
            "{python}",
            "-IB",
            "-c",
            f"""from pathlib import Path
if not Path('a').exists():
    raise SystemExit(1)
state=Path({str(flag)!r})
ok=state.exists()
state.touch()
raise SystemExit(int(not ok))
""",
        ]
        gate = {
            **TASK,
            "checks": {"local": cmd, "combined": check("P('a').exists() and P('b').exists()")},
            "isolate": {"local": ["a"]},
            "defer": [],
        }
        child = self.root / "refinement"
        result = certify(log, folder / "report.json", gate, repeat=2, refine_to=child)
        self.assertTrue(all(r["passed"] for r in result["confirmations"]))
        self.assertTrue(all(r["passed"] is False for r in result["inputs"]))
        self.assertEqual(result["status"], "inconclusive")
        self.assertFalse(result["new_over_failed_pool"])
        self.assertFalse(child.exists())
