"""Replay two known multi-worker wins and one attainable miss with the installed CLI."""

from __future__ import annotations

import argparse
import ast
import json
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from mosaic.workspace import git

from .distance_study import generate
from .evidence import read, require, sha
from .history_replay import BRANCHES, history
from .record_inputs import MODULES, Library
from .relation_study import spent, timer
from .study import atomic
from .verify_records import FROZEN, PUBLIC, read_gz

JOBS = ("colorsys-412107", "statistics-412102", "statistics-412104")
SUITES = {"colorsys": "ColorsysTest", "statistics": "TestQuantiles"}
LOAD = """import importlib, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path("Lib").resolve()))
sys.modules.pop(name, None)
subject = importlib.import_module(name)
assert Path(subject.__file__).resolve() == Path("Lib", name + ".py").resolve()
"""
TEST = """
class Contract(unittest.TestCase):
    def test_record(self):
        values = []
        for args, _ in cases:
            try:
                values.append(("value", getattr(subject, fn)(*args)))
            except (ArithmeticError, TypeError, IndexError, ValueError, KeyError, AttributeError) as exc:
                values.append(("error", type(exc).__name__))
        self.assertEqual(values, [v for _, v in cases])
"""
GATE = """
import json, random, hashlib
random.seed(412101)
test = importlib.import_module("test.test_" + name)
assert getattr(test, name) is subject
suite = unittest.defaultTestLoader.loadTestsFromTestCase(getattr(test, suite_name))
ids = [t.id() for t in suite]
result = unittest.TestResult()
suite.run(result)
assert ids and result.testsRun == len(set(ids)) == len(ids)
assert not (result.skipped or result.unexpectedSuccesses or result.expectedFailures)
print(json.dumps({"ids": ids, "failures": [t.id() for t, _ in result.failures],
    "errors": [t.id() for t, _ in result.errors],
    "test_sha": hashlib.sha256(Path(test.__file__).read_bytes()).hexdigest(),
    "source_sha": hashlib.sha256(Path(subject.__file__).read_bytes()).hexdigest()}))
"""


def run(root, key, trial, exe, *, upstream=False):
    start = timer()
    root.mkdir(parents=True, exist_ok=False)
    repo = root / "repo"
    repo.mkdir()
    name, seed = key.split("-")
    k = Library(name)
    path = f"Lib/{name}.py"
    original = Path(sysconfig.get_path("stdlib"), name + ".py").read_text()
    require(original.count(k.text) == 1 and ast.literal_eval(repr(k.public)) == k.public, "fixture")
    base, runs, _, _ = generate(k, int(seed))
    require(sha(base) == trial["source"], "source")
    prefix = f"name={name!r}\n"
    fixture = prefix + LOAD + f"fn={k.fn!r}\ncases={k.public!r}\n" + TEST

    if upstream:
        fixture = (
            prefix
            + LOAD
            + f"""
import random
random.seed(412101)
tests = importlib.import_module("test.test_" + name)
assert getattr(tests, name) is subject
Selected = getattr(tests, {SUITES[name]!r})
"""
        )

    def source(text):
        return {path: original.replace(k.text, text)}

    history(
        repo,
        {**source(base), "tests/test_record.py": fixture},
        [(i, source(t)) for i, r in enumerate(runs) for t in r],
    )
    cli = [exe, "--state", str(root / "state")]
    costs = {"prepare": spent(start)}

    def invoke(stage, args, codes=(0,)):
        t = timer()
        p = subprocess.run(args, cwd=repo, capture_output=True, timeout=7200, check=False)
        costs[stage] = spent(t)
        require(p.returncode in codes, p.stderr.decode(errors="replace")[-1200:])
        v = json.loads(p.stdout)
        atomic(root / (stage + ".json"), v)
        return v

    def gate(stage):
        script = prefix + f"suite_name={SUITES[name]!r}\n" + LOAD + GATE
        return invoke(stage, [sys.executable, "-I", "-B", "-c", script])

    before = gate("before")
    require(before["failures"] or before["errors"], "unchanged base passed upstream")
    request = [*cli, "rescue", "--budget", "8", "--timeout", "300", "--json"]
    if upstream:
        request.append("--source-errors")
    for b in BRANCHES:
        request += ["--branch", b]
    result = invoke("rescue", request, (0, 1))
    require(
        result["audited"] and result["checks"] == (len(before["ids"]) if upstream else 1),
        "invalid contract",
    )
    report = read(Path(result["report"]))
    arm = trial["arms"]["record"]
    require(not git(repo, "status", "--porcelain"), "modified checkout")
    if upstream:
        require(sorted(before["ids"]) == report["names"], "upstream test IDs")
        require(
            sorted(report["trace"][0].get("source_errors", {})) == sorted(before["errors"]),
            "base errors",
        )
        require(
            all(
                v == (t not in before["errors"] + before["failures"])
                for t, v in report["trace"][0]["checks"].items()
            ),
            "base verdicts",
        )
    else:
        require(result["status"] == arm["status"], "changed decision")
    require(
        all(
            r["passed"] is not None and r["passed"] != (1 << result["checks"]) - 1
            for r in report["trace"]
            if r["role"] in ("base", "input")
        ),
        "passing input",
    )
    details = {
        "key": key,
        "status": result["status"],
        "tests": len(before["ids"]),
        "base_failures": len(before["failures"]),
        "base_errors": len(before["errors"]),
        "ids": sha(before["ids"]),
        "test_sha": before["test_sha"],
        "base_sha": before["source_sha"],
        "test_processes": result["test_processes"],
        "commits": sum(map(len, runs)),
        "snapshots": result["snapshots"],
        "attempts": result["attempts"],
        "costs": costs,
        "decisions": [r["decision"].get("arm") for r in report["trace"] if r["role"] == "search"],
    }
    if result.get("patch"):
        require(
            report["cross_run_required"] and result["new_over_failed_pool"], "original coverage"
        )
        if not upstream:
            require(arm["chosen"] == sha(k.text), "incorrect choice")
        git(repo, "apply", "--check", result["patch"])
        git(repo, "apply", result["patch"])
        require(sha((repo / path).read_bytes()) == MODULES[name][1], "wrong module")
        for i in range(2):
            after = gate("upstream" + str(i))
            require(
                after == {**before, "source_sha": MODULES[name][1], "errors": [], "failures": []},
                "upstream drift",
            )
        details.update(verified_sha=MODULES[name][1], upstream_runs=2)
    else:
        reply = invoke("reproduce", [*cli, "reproduce", result["next"]])
        require(
            reply["status"] == "reproduced"
            and reply["missing"]
            and reply["missing"] == result["missing"],
            "wrong handoff",
        )
        details.update(reproduced=True, recheck_processes=reply["test_processes"])
    details["overall"] = spent(start)
    atomic(root / "summary.json", details)
    print(details, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--case", choices=JOBS)
    parser.add_argument(
        "--upstream", action="store_true", help="use the upstream class as the search objective"
    )
    args = parser.parse_args()
    public = read_gz(PUBLIC)
    require(sha(public) == FROZEN, "public pin")
    binary = shutil.which("mosaic")
    require(binary, "install this checkout first")
    for job in [args.case] if args.case else JOBS:
        run(
            args.folder.resolve() / job,
            job,
            public["rows"][job],
            str(Path(binary).resolve()),
            upstream=args.upstream,
        )
