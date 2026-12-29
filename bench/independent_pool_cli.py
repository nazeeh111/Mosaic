"""Replay fixture display via the public CLI in a new, local Git fixture."""

from __future__ import annotations

import argparse
import io
import json
import runpy
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path


def probe():
    """Adapt the public checks to Mosaic's batch probe format under historical Python."""
    _, _, script, *names = sys.argv
    sys.argv = [script, "7205", "src", "deps"]
    stdout = io.StringIO()
    with redirect_stdout(stdout):
        runpy.run_path(script, run_name="__main__")
    result = json.loads(stdout.getvalue())
    if "load" in result:
        print(json.dumps(dict.fromkeys(names, False)))
    else:
        print(json.dumps(result["checks"]))


def main():
    from mosaic.workspace import digest, git

    from .evidence import read, require
    from .independent_pool import PROBE, PYTHON, clock, elapsed, populate, put
    from .independent_pool_inputs import inputs
    from .independent_pool_verify import load, verify
    from .sources import DATA, manifest

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument(
        "folder", type=Path, help="new private directory, including the Git fixture"
    )
    parser.add_argument("--method", choices=("adaptive", "whole"), default="adaptive")
    args = parser.parse_args()
    start = clock()
    public = load(args.public)
    verify(public)
    case = public["cases"]["7205"]
    choice = case["decisions"][args.method]
    folder = args.folder.resolve()
    repo = folder / "fixture"
    folder.mkdir(parents=True, exist_ok=False)
    repo.mkdir()
    n, files, base, _ = next(inputs())
    require(n == "7205" and digest(base) == case["base"], "base changed")
    require(digest({k: digest(v) for k, v in files.items()}) == case["support"], "support changed")
    populate(repo, files)
    git(repo, "init", "-q")
    require(Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()) == repo, "fixture")
    git(repo, "add", "--", "src", "deps")
    git(
        repo,
        "-c",
        "user.name=Mosaic",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-q",
        "-m",
        "Reviewed pytest fixture",
    )
    checks = case["checks"]
    task = {
        "version": 1,
        "goal": "Show parameter values including bytes under Python -bb",
        "paths": list(base),
        "timeout": 300,
        "probe": {
            "names": checks,
            "argv": [PYTHON, "-ISBbb", str(Path(__file__).resolve()), "probe", str(PROBE), *checks],
        },
    }
    config = folder / "task.json"
    config.write_text(json.dumps(task))
    times = []

    def cli(*argv):
        before = clock()
        command = [sys.executable, "-B", "-m", "mosaic", "--state", folder / "state", *argv]
        value = json.loads(subprocess.check_output(command))
        times.append({"step": argv[0], **elapsed(before)})
        print(argv[0], times[-1]["wall"], flush=True)
        return value

    cli("init", config, "--repo", repo)
    lock = manifest(expanded=True)["submissions"]
    entries = {k: v["tree"] for k, v in case["pool"].items() if "tree" in v}
    for run in sorted(entries, key=entries.get):
        data = DATA / "pred" / (run + ".jsonl")
        require(digest(data.read_bytes()) == lock[run]["pred"], "changed predictions")
        result = cli("ingest", run, data, "--instance", "pytest-dev__pytest-7205")
        require(result["accepted"] == 1 and not result["rejected"], "ingest failed")
    saved = cli(
        "recover",
        "--method",
        args.method,
        "--budget",
        str(public["budget"]),
        "--seed",
        str(public["seed"]),
        "--no-reduce",
    )
    output = Path(saved["directory"])
    report = read(output / "report.json")
    patch = output / "solution.patch"
    audit = cli("audit", output / "report.json")
    tested = cli("verify", "--patch", patch)
    git(repo, "apply", "--check", str(patch))
    require(not git(repo, "status", "--porcelain"), "dirty fixture")
    require({e["run"]: e["tree"] for e in report["snapshots"]} == entries, "changed inputs")
    require(audit["consistent"] and audit["decision_replay"] and tested["passed"], "bad audit")
    require(
        tested["tree"] == report["tree"] == choice["selected"]
        and digest(patch.read_bytes()) == report["patch_sha256"] == choice["patch"],
        "changed patch",
    )
    require(report["new_over_failed_pool"] and report["cross_run_required"], "unexpected origin")
    require(
        report["cost"]["recovery_model_calls"] == 0 and report["cost"]["total_agent_usd"] is None,
        "cost accounting",
    )
    require(report["attempts"] == len(choice["trials"]), "trial count")
    receipt = {
        "public": digest(args.public.read_bytes()),
        "method": args.method,
        "tree": tested["tree"],
        "patch": report["patch_sha256"],
        "attempts": report["attempts"],
        "contributors": audit["contributors"],
        "cost": report["cost"],
        "cli": times,
        "total": elapsed(start),
    }
    put(folder / "receipt.json.gz", receipt)
    print(receipt["tree"], receipt["total"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["probe"]:
        probe()
    else:
        main()
