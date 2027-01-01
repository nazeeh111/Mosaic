"""Replay a signed-zero handoff from ten pinned submissions, without a saved ledger."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from mosaic.edits import Space
from mosaic.execution import evaluate
from mosaic.offsets import proposals
from mosaic.workspace import Workspace, git

from .collective_runtime import clock, spent
from .evidence import ROOT, read, require, sha
from .native import apply_bytes, checkout, python, run, upstream_diff
from .native import read as files
from .offset_study import METHODS
from .sources import CASES, DATA, LOCK, build_pool, candidates, prepare
from .study import atomic, patch

CASE = "11206"
POOL = "02be01cae6ac8be6caaaf27bc7f52bc3db134985d90fb66f6ddd254cd74c1671"
WITNESS = "3517e5811d0c685bd945626e71a5cf9c16ecd1a22d2d9cb76f1e71a797be7331"
MASK = 4722366482878235148288
NAMES = ["tiny", "tiny-comma", "unbounded", "ordinary", "whole", "negative", "signed-zero"]


def rebuild(source):
    lock = read(LOCK)
    base, inputs = build_pool(CASE, source, candidates(lock, [CASE])[CASE])
    require(sha(inputs) == POOL, "different archive or input order")
    space = Space(base, list(inputs.values()))
    require(space.valid(MASK), "earlier interchange no longer available")
    witness = space.render(MASK)
    require(sha(witness) == WITNESS, "wrong prior repair")
    return base, witness


def command(check, src, *args):
    return [
        python(CASE),
        "-I",
        "-B",
        str(ROOT / "decimal_check.py"),
        check,
        str(src),
        str(DATA / "deps"),
        *map(str, args),
    ]


def public(root, source, base, witness):
    repo = root / "repo"
    for name, text in base.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(
        repo,
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=local@localhost",
        "-c",
        "commit.gpgSign=false",
        "commit",
        "-qm",
        CASE,
    )
    spec = {
        "version": 1,
        "goal": "Recheck the signed-zero handoff",
        "paths": CASES[CASE],
        "timeout": 300,
        "probe": {"argv": command("signed", source), "names": NAMES},
    }
    ws = Workspace(repo, root / "state", "HEAD", spec)
    fp = ws.fingerprint()

    def measure(tree):
        t = clock()
        delta = ws.patch(tree)
        observation = evaluate(ws, tree, patch=delta if delta else None, fingerprint=fp)
        require(
            not observation["error"]
            and not observation.get("unknown")
            and len(observation["commands"]) == 1,
            "probe failed",
        )
        return {
            "tree": sha(tree),
            "patch": sha(delta),
            "passed": observation["passed"],
            "time": spent(t),
        }

    controls = [measure(base), measure(witness)]
    require([q["passed"] for q in controls] == [60, 63], "changed public controls")
    results = {}
    for name in METHODS:
        start = clock()
        trials, confirmations = [], []
        for edit, tree in proposals(base, witness, lexical=name == "lexical"):
            verdict = measure(tree)
            trials.append({**verdict, "edit": [edit.line, edit.role, edit.shift]})
            print(name, len(trials), trials[-1]["edit"], verdict["passed"], flush=True)
            if verdict["passed"] == ws.target:
                confirmations = [measure(tree) for _ in range(2)]
                require(all(r["passed"] == ws.target for r in confirmations), "unstable patch")
                break
            if len(trials) == 8:
                break
        results[name] = {"trials": trials, "confirmations": confirmations, "time": spent(start)}
    ws.require_fingerprint(fp)
    return {"controls": controls, "methods": results}


def rebuild_winners(base, witness, record):
    answers = {}
    for method in METHODS:
        row = record["methods"][method]
        trials = row["trials"]
        require(1 <= len(trials) <= 8, "budget")
        options = proposals(base, witness, lexical=method == "lexical")
        for i, trial in enumerate(trials):
            edit, tree = next(options)
            require(
                sha(tree) == trial["tree"]
                and sha(patch(base, tree)) == trial["patch"]
                and [edit.line, edit.role, edit.shift] == trial["edit"],
                "different option",
            )
            if trial["passed"] == 127:
                require(
                    i + 1 == len(trials)
                    and len(row["confirmations"]) == 2
                    and all(
                        q["tree"] == trial["tree"] and q["passed"] == 127
                        for q in row["confirmations"]
                    ),
                    "confirmations",
                )
                answers[trial["tree"]] = tree
    return answers


def grade(source, base, witness, prior):
    outcomes = {}
    answers = rebuild_winners(base, witness, prior)
    with checkout(CASE, tests=False) as gold:
        apply_bytes(gold, upstream_diff(CASE, False))
        for oid, tree in answers.items():
            delta = patch(base, tree)
            upstream = []
            for _ in range(2):
                with checkout(CASE, tests=True) as gate:
                    apply_bytes(gate, delta)
                    require(sha(files(gate, CASE)) == oid, "reapplied patch")
                    outcome = run(CASE, gate, "oracle")
                    require("error" not in outcome, "failed upstream process")
                    upstream.append({k: v for k, v in outcome.items() if k != "tail"})
                    print("upstream", outcome.get("passed"), outcome.get("executed"), flush=True)
            checks = {}
            with checkout(CASE, tests=False) as current:
                apply_bytes(current, delta)
                require(sha(files(current, CASE)) == oid, "reapplied patch")
                for label in ("previous", "boundary"):
                    cmd = command("audit", source, current, gold)
                    if label == "boundary":
                        cmd[3] = str(ROOT / "offset_grid.py")
                    start = clock()
                    proc = subprocess.run(
                        cmd,
                        cwd=current,
                        env={"HOME": str(current), "PATH": os.defpath, "TZ": "UTC", "LC_ALL": "C"},
                        timeout=300,
                        check=True,
                        capture_output=True,
                    )
                    checks[label] = {**json.loads(proc.stdout), "time": spent(start)}
                    print(label, checks[label], flush=True)
            outcomes[oid] = {"upstream": upstream, **checks}
    return {"public": sha(prior), "outcomes": outcomes}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--public", type=Path)
    args = p.parse_args()
    require(not args.output.exists(), "choose a fresh output path")
    start = clock()
    prepare(read(LOCK), CASE)
    with checkout(CASE, tests=False) as source:
        base, witness = rebuild(source)
        if args.public:
            result = grade(source, base, witness, read(args.public))
        else:
            with tempfile.TemporaryDirectory(prefix="offset-") as tmp:
                result = public(Path(tmp), source, base, witness)
    result.update(base=sha(base), witness=WITNESS, pool=POOL, total=spent(start))
    atomic(args.output, result)
    print(sha(result), result["total"])


if __name__ == "__main__":
    main()
