"""Controlled integration replay of earlier tests and independent regression checks."""

from __future__ import annotations

import argparse
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

from mosaic.ledger import Ledger
from mosaic.workspace import git

from .evidence import ROOT, read, require, sha
from .relation_study import spent, timer
from .study import atomic

SOURCE = ROOT / "results/challenge/transfer"
INDEX = SOURCE / "transfer.json"
PANEL = read(INDEX)
PAIRS = PANEL["cohort"]["pairs"]
ANCHORS = ("01-05", "02-09", "06-03")
POLICIES = {
    "passive": ["--pytest", "tests"],
    "explore": ["--explore", "1", "--pytest", "tests"],
    "static": ["--explore", "1"],
}


def load(src, task, part):
    pair = PAIRS[task]
    module = pair["entry"].split(":")[0]
    name = module if part in ("old", "fix") else pair["early"]
    key = f"{part}/{name}"
    data = (src / task / key).read_bytes()
    require(sha(data) == pair["files"][key]["sha256"], "different source or tests")
    return name, data.decode()


def setup(src, key, root):
    repo = root / "repo"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    fixed = {}
    group = [key, *[k for k in ANCHORS if k[:2] != key[:2]]]
    for k in group:
        module, data = load(src, k, "old")
        (repo / module).write_text(data)
        fixed[module] = load(src, k, "fix")[1]
        _, test = load(src, k, "early" if k == key else "sealed")
        (repo / "tests").mkdir(exist_ok=True)
        (repo / "tests" / ("test_" + module)).write_text(test)
    git(repo, "add", "--all")
    git(
        repo,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.org",
        "commit",
        "-qm",
        "historical inputs",
    )
    files = []
    for name in sorted(fixed):
        path = repo / name
        original = path.read_bytes()
        path.write_text(fixed[name])
        out = root / (name + ".patch")
        out.write_bytes(git(repo, "diff", "--", name))
        path.write_bytes(original)
        files.append(str(out))
    return repo, files, fixed


def run(args):
    start = timer()
    p = subprocess.run(
        [sys.executable, "-B", "-m", "mosaic", *args],
        check=False,
        capture_output=True,
        timeout=3600,
    )
    record = {"time": spent(start), "exit": p.returncode}
    if p.returncode:
        record["error"] = sha(p.stderr)
        print("command", p.returncode, p.stderr.decode(errors="replace")[-220:], flush=True)
    return record, json.loads(p.stdout) if p.stdout else None


def evaluate(src, key, tree):
    """The later test for the hidden component is only run in this fresh directory."""
    cost = timer()
    result = []
    for _ in range(2):
        with tempfile.TemporaryDirectory(prefix="mosaic-review-grade-") as d:
            folder = Path(d)
            for path, value in tree.items():
                (folder / path).write_text(value)
            (folder / "test_regression.py").write_text(load(src, key, "sealed")[1])
            step = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    "-c",
                    "import sys,pytest;sys.path.insert(0,'.');sys.exit(pytest.main(['-q','-p','no:cacheprovider','test_regression.py']))",
                ],
                env={"PATH": os.environ["PATH"], "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
                cwd=d,
                timeout=180,
                capture_output=True,
                check=False,
            )
            result.append(step.returncode)
    return {"exit": result, "time": spent(cost)}


def plain(value):
    if isinstance(value, list):
        return list(map(plain, value))
    if isinstance(value, dict):
        if "raises" in value:
            return {"raises": value["raises"].removeprefix("builtins.")}
        if "returns" in value:
            return {"returns": plain(value["returns"])}
        if "record" in value:
            return plain(value["record"][2])
        if "tuple" in value:
            return plain(value["tuple"])
        if "dict" in value:
            return {k: plain(x) for k, x in value["dict"].items()}
    return value


def independent(src, key, args):
    """Run the original standalone historical judge on both exact module slices."""
    start = timer()
    answers = []
    path, name = PAIRS[key]["entry"].split(":")
    for rev in ("old", "fix"):
        load(src, key, rev)
        p = subprocess.run(
            [sys.executable, "-IBS", str(SOURCE / "judge.py"), str(src / key / rev / path), name],
            input=json.dumps(args).encode(),
            capture_output=True,
            timeout=120,
            check=True,
        )
        answers.append(json.loads(p.stdout))
    return answers, spent(start)


def trial(src, key, folder, judge):
    root = folder / key
    start = timer()
    repo, files, fixed = setup(src, key, root)
    state = root / "ledger"
    initial, cli = run(
        [
            "--state",
            str(state),
            "rescue",
            "--repo",
            str(repo),
            "--runner",
            "pytest",
            "--budget",
            "1",
            "--timeout",
            "120",
            "--json",
            *files,
        ]
    )
    outcome = {"setup": spent(start), "rescue": initial, "union": sha(fixed), "methods": {}}
    if not cli or cli["status"] != "recovered":
        return outcome
    r = read(Path(cli["report"]))
    with Ledger(state) as ledger:
        selected = ledger.ws.apply(Path(cli["patch"]).read_bytes())
        require(sha(selected) == r["tree"], "wrong initial patch")
        initial.update(
            winner=r["tree"],
            input_verdicts=[x["passed"] for x in r["trace"]],
            target=ledger.ws.target,
            attempts=r["attempts"],
            diagnosis=r["new_over_failed_pool"],
            multi=r["cross_run_required"],
            tests=r["cost"]["test_processes"] + 1,
            inference=r["cost"]["recovery_model_calls"],
        )
    nominations = {}
    for method, flags in POLICIES.items():
        obs, item = run(["--state", str(state), "challenge", "--json", *flags])
        if item:
            obs.update(
                {
                    k: item[k]
                    for k in ("basis", "versions", "call", "cost", "observations", "status")
                }
            )
            obs["additional"] = [(q["tree"], q["status"]) for q in item.get("exploration", ())]
            if item["status"] == "difference":
                nominations[method] = item
        outcome["methods"][method] = obs
        print(key, method, obs.get("status"), obs.get("call"), flush=True)
    # All public choices have been made. Only the pre-existing, separate
    # historical scorer can assign a supported behavior label.
    for method, reply in nominations.items():
        obs = outcome["methods"][method]
        choices = {key: c for c in reply["choices"] for key in c["versions"]}
        if reply["call"] != PAIRS[key]["entry"] or sha(fixed) not in choices:
            continue
        rejected = choices[sha(selected)]
        accepted = choices[sha(fixed)]
        args = reply["arguments"]
        actual, clock = independent(src, key, args)
        require(
            sha(actual) == sha([plain(rejected["result"]), plain(accepted["result"])]),
            "independent outcome mismatch",
        )
        label = judge(key, args, *actual)
        obs.update(
            input=sha(args), family=label, arguments=args, versions_checked=actual, judge_time=clock
        )
        if label and method == "explore":
            # The known fixed version simulates an expert supplying the answer.
            record, applied = run(
                [
                    *reply["replay"][1:],
                    "--accept",
                    accepted["id"],
                    "--to",
                    str(root / "child"),
                    "--json",
                ]
            )
            if applied:
                approved = applied["extension"]["reviewed"]
                with Ledger(root / "child") as child:
                    patch = Path(approved["path"]).read_bytes()
                    tree = child.ws.apply(patch)
                    require(
                        tree == fixed and sha(patch) == approved["patch_sha256"], "different choice"
                    )
                    require(
                        len(approved["measurements"]) == 2
                        and all(
                            child.evidence(approved["tree"], approved["fingerprint"], e)["passed"]
                            == child.ws.target
                            for e in approved["measurements"]
                        ),
                        "invalid confirmations",
                    )
                record.update(
                    tree=sha(tree),
                    patch=sha(patch),
                    tests=approved["commands"],
                    cost=applied["cost"],
                )
            obs["review"] = record
    outcome["grade"] = {"earlier": evaluate(src, key, selected), "union": evaluate(src, key, fixed)}
    return outcome


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixtures", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    require(
        sha(INDEX.read_bytes())
        == "c54167c5f9c07a62380e7368cde4e559f151c764df578d3180201f27ccc57fe7",
        "transfer panel",
    )
    scorer = SOURCE / "judge.py"
    require(sha(scorer.read_bytes()) == PANEL["scorer"], "judge")
    judge = runpy.run_path(str(scorer))["historical"]
    folder = a.out.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    files = {
        p: sha((ROOT.parent / p).read_bytes())
        for p in (
            "bench/review_study.py",
            "mosaic/challenge.py",
            "mosaic/extension.py",
            "mosaic/cli.py",
            "mosaic/rescue.py",
            "mosaic/engine.py",
        )
    }
    if not (folder / "pin.json").exists():
        atomic(folder / "pin.json", files)
    require(read(folder / "pin.json") == files, "changed driver")
    for key in PAIRS:
        path = folder / (key + ".json")
        if not path.exists():
            start = timer()
            r = trial(a.fixtures, key, folder, judge)
            atomic(path, {**r, "time": spent(start)})
        result = read(path)
        print(
            key,
            result["time"],
            {m: d.get("family") for m, d in result["methods"].items()},
            flush=True,
        )


if __name__ == "__main__":
    main()
