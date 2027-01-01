"""Recover from the *two rejected* decimal programs. Grade only after closing search."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from mosaic.audit import audit
from mosaic.control import certify
from mosaic.edits import Space
from mosaic.engine import recover
from mosaic.ledger import Ledger
from mosaic.workspace import git

from .collective_runtime import clock, spent
from .evidence import ROOT, read, require, sha
from .native import apply_bytes, checkout, python, run, upstream_diff
from .native import read as files
from .offset_decimal import CASE, NAMES, WITNESS, command, rebuild, rebuild_winners
from .sources import CASES, DATA, LOCK, prepare, unpack
from .study import atomic

FIRST = ROOT / "results" / "offset-decimal-public.json"
MODES = ("ordinary", "compose")


def probe(src, mode, *args, limits=False):
    return [
        python(CASE),
        "-I",
        "-B",
        str(ROOT / ("limit_probe.py" if limits else "choice_probe.py")),
        mode,
        str(src),
        str(DATA / "deps"),
        *map(str, args),
    ]


def contract(src, limits=False):
    spec = {
        "version": 1,
        "paths": CASES[CASE],
        "goal": "Preserve both signed-zero distinctions.",
        "timeout": 300,
        "probe": {"names": NAMES, "argv": command("signed", src)},
        "checks": {"positive-precision": probe(src, "regression")},
    }
    if limits:
        spec["checks"]["wider"] = probe(src, "regression", limits=True)
    return spec


def public(root, limits=False, single=False):
    start = clock()
    root.mkdir(parents=True)
    src = root / "pinned"
    unpack(CASE, src, include_tests=False)
    base, first = rebuild(src)
    versions = {"first-repair": first}
    if not single:
        prior = read(FIRST)
        require(
            sha(prior) == "36a06b172074e4ff52e63357120597df410d21b9fdbc30fe77615b4286a8da97",
            "wrong previous patch",
        )
        (second,) = rebuild_winners(base, first, prior).values()
        versions["rejected-adjustment"] = second
    # The previous optional composer had no additional programs for this pair.
    legacy = Space(
        base, list(versions.values()), compose=True, composition_version=4 if single else 2
    )
    require(not legacy.compositions, "nonempty legacy composer")
    repo = root / "repo"
    for name, text in base.items():
        path = repo / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(text.encode())
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(
        repo,
        "-c",
        "user.name=Example",
        "-c",
        "user.email=local@localhost",
        "-c",
        "commit.gpgSign=false",
        "commit",
        "-qm",
        CASE,
    )
    data = {
        "input": WITNESS if single else sha(prior),
        "trees": [sha(t) for t in versions.values()],
        "legacy": 0,
        "methods": {},
    }
    if single:
        data["single"] = True
    if limits:
        data["limits"] = True
    for mode in MODES:
        t = clock()
        with Ledger(root / mode, repo, contract(src, limits)) as log:
            for label, tree in versions.items():
                log.record(label, "generated", tree)
            result, folder = recover(
                log, budget=16 if single else 8, compose=mode == "compose", repeat=2
            )
            review = audit(log, folder / "report.json")
            require(review["decision_replay"] and review["consistent"], "replay")
            trace = result["trace"]
            firsts = trace[1 : 1 + len(versions)]
            require(
                [q["tree"] for q in firsts] == data["trees"]
                and all(q["passed"].bit_count() == 7 for q in firsts)
                and (single or firsts[0]["passed"] | firsts[1]["passed"] == 255),
                "different controls",
            )
            record = {
                "status": result["status"],
                "report": folder.name,
                "trials": result["attempts"],
                "trace": [[q["role"], q["tree"], q["passed"]] for q in trace],
                "candidate": result["tree"] if result["winner"] is not None else None,
                "choice": result.get("compositions", {}).get(str(result["winner"])),
                "confirmations": [q["passed"] for q in result["confirmations"]],
                "processes": result["cost"]["test_processes"],
                "model_calls": result["cost"]["recovery_model_calls"],
                "time": spent(t),
            }
            if single:
                record["decisions"] = [q["decision"] for q in trace if q["role"] == "search"]
            data["methods"][mode] = record
            print(mode, record["status"], record["trials"], record["choice"], flush=True)
    data["total"] = spent(start)
    atomic(root / "public.json", data)
    print(sha(data), data["total"])


def evaluate(root, src, gold, argv):
    cmd = command("audit", src, root, gold) if argv != "fresh" else probe(src, "gate", gold)
    if argv == "boundary":
        cmd[3] = str(ROOT / "offset_grid.py")
    if argv == "extended":
        cmd = probe(src, "gate", gold, limits=True)
    start = clock()
    completed = subprocess.run(
        cmd,
        cwd=root,
        env={"PATH": os.defpath, "HOME": str(root), "LC_ALL": "C", "TZ": "UTC"},
        timeout=300,
        check=True,
        capture_output=True,
    )
    return {**json.loads(completed.stdout), "time": spent(start)}


def grade(root, plan):
    start = clock()
    require(plan == read(root / "public.json"), "different nominations")
    src = root / "pinned"
    answers = {}
    limits = plan.get("limits", False)
    groups = ["previous", "boundary", "fresh"]
    if limits:
        groups.append("extended")
    with checkout(CASE, tests=False) as gold:
        apply_bytes(gold, upstream_diff(CASE, False))
        gate = {
            "version": 1,
            "paths": CASES[CASE],
            "goal": "Reserved decimal comparisons",
            "timeout": 300,
            "probe": {"names": [groups[-1]], "argv": probe(src, "certify", gold, limits=limits)},
        }
        for mode, record in plan["methods"].items():
            if record["candidate"] is None:
                continue
            with Ledger(root / mode) as log:
                where = log.state / "results" / record["report"]
                require(
                    log.ws.spec == contract(src, limits)
                    and log.report(record["report"])["tree"] == record["candidate"],
                    "report identity",
                )
                receipt = certify(log, where / "report.json", gate, repeat=2)
                public_patch = (where / "solution.patch").read_bytes()
            print("gate", mode, receipt["status"], flush=True)
            tests = []
            for _ in range(2):
                with checkout(CASE, tests=True) as actual:
                    apply_bytes(actual, public_patch)
                    require(sha(files(actual, CASE)) == record["candidate"], "incorrect patch")
                    verdict = run(CASE, actual, "oracle")
                    require("error" not in verdict, "inconclusive test")
                    tests.append({k: v for k, v in verdict.items() if k != "tail"})
                    print("upstream", verdict["passed"], verdict["executed"], flush=True)
            with checkout(CASE, tests=False) as actual:
                apply_bytes(actual, public_patch)
                require(sha(files(actual, CASE)) == record["candidate"], "file identity")
                results = {k: evaluate(actual, src, gold, k) for k in groups}
                print(results, flush=True)
            answers[mode] = {"gate": receipt, "upstream": tests, **results}
    result = {"public": sha(plan), "methods": answers, "total": spent(start)}
    atomic(root / "grade.json", result)
    print(sha(result), result["total"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--public", type=Path)
    parser.add_argument(
        "--limits",
        action="store_true",
        help="promote the out-of-domain discrepancies before search",
    )
    parser.add_argument(
        "--single",
        action="store_true",
        help="start from just the first witness under the wider contract",
    )
    args = parser.parse_args()
    prepare(read(LOCK), CASE)
    if args.public:
        require(not args.limits and not args.single, "the public record selects the checks")
        require(not (args.root / "grade.json").exists(), "already graded")
        grade(args.root.resolve(), read(args.public))
    else:
        public(args.root.resolve(), args.limits or args.single, args.single)
