"""Exercise the public selection, rejected gate, refinement and one-proposal search."""

from __future__ import annotations

import argparse
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from mosaic.ledger import Ledger
from mosaic.workspace import git

from .alignment_pool import ROOT, TRIALS, load
from .contract_study import run
from .evidence import read, require, sha
from .native import python
from .sources import unpack
from .study import atomic
from .verify_alignment import PUBLIC, read_gz

CASE = "11292"
DRIVER = ROOT / "fixtures/overriding.py"


def task():
    pool, base, inputs = load(CASE)
    data = read_gz(PUBLIC)[CASE]
    require(pool == data["identity"]["pool"], "changed submissions")
    spec = {
        "version": 1,
        "goal": "Keep the command option available with custom arguments.",
        "paths": list(base),
        "support": ["django"],
        "timeout": 300,
    }

    def command(mode):
        return [str(python(CASE)), "-IB", str(DRIVER), mode, str(TRIALS / "deps")]

    return (
        pool,
        base,
        inputs,
        {
            **spec,
            "probe": {
                "argv": [*command("public"), str(DRIVER.with_name("alignment.py"))],
                "names": data["public"]["names"],
            },
        },
        {**spec, "checks": {"override": command("override")}},
    )


def prepare(folder):
    start = time.monotonic()
    pool, base, inputs, spec, gate = task()
    folder.mkdir(parents=True, exist_ok=False)
    source = folder / "source"
    unpack(CASE, source, include_tests=False)
    git(source, "init", "-q", "-b", "local")
    git(source, "add", "-f", "--", "django")
    git(
        source,
        "-c",
        "user.name=Trial",
        "-c",
        "user.email=test@localhost",
        "commit",
        "-qm",
        pool["task"]["base"],
    )
    atomic(folder / "task.json", spec)
    atomic(folder / "gate.json", gate)
    with Ledger(folder / "state", source, spec) as log:
        require(log.ws.base == base, "base mismatch")
    atomic(
        folder / "setup.json",
        {
            "seconds": time.monotonic() - start,
            "pool": sha(pool),
            "sources": {
                f: sha((ROOT / "fixtures" / f).read_bytes())
                for f in ("alignment.py", "overriding.py")
            },
        },
    )
    for index, key in enumerate(inputs):
        patch = TRIALS / CASE / "review" / (key + ".patch")
        entry = run(folder / "state", "snapshot", f"submitted-{index}", "--patch", patch)
        require(entry["result"]["tree"] == key, "different Git application")
        atomic(folder / f"snapshot-{index}.json", entry)


def run_once(folder, name, state, *commands):
    path = folder / (name + ".json")
    if not path.exists():
        atomic(path, run(state, *commands))
    item = read(path)
    print(name, item["exit"], item["result"].get("status"), round(item["seconds"], 2), flush=True)
    return item["result"]


def compare(folder, stage):
    source = folder / "state"
    revised = folder / "revised"
    if stage == "public":
        if not folder.exists():
            prepare(folder)
        pool, _, inputs, spec, gate = task()
        require(
            sha(pool) == read(folder / "setup.json")["pool"]
            and read(folder / "task.json") == spec
            and read(folder / "gate.json") == gate,
            "study drift",
        )
        with Ledger(source) as log:
            require([e["tree"] for e in log.snapshots()] == list(inputs), "incomplete snapshots")
        selected = run_once(folder, "selection", source, "recover", "--budget", 0)
        report = Path(selected["directory"]) / "report.json"
        require(
            read(report)["tree"] == next(iter(inputs)) and selected["status"] == "selected",
            "selection drift",
        )
        require(
            not revised.exists() or (folder / "certificate.json").exists(), "interrupted extension"
        )
        receipt = run_once(
            folder,
            "certificate",
            source,
            "certify",
            report,
            "--gate",
            folder / "gate.json",
            "--refine-to",
            revised,
        )
        require(
            receipt["status"] == "rejected" and len(receipt["refinement"]["blocked"]) == 2,
            "wrong rejections",
        )
        return
    require((folder / "certificate.json").is_file(), "run the public phase first")
    branch = folder / ("state-" + stage)
    if not branch.exists():
        branch.mkdir(mode=0o700)
        (branch / ".gitignore").write_text("*\n")
        with (
            Ledger(revised) as pristine,
            closing(sqlite3.connect(branch / "mosaic.sqlite3")) as target,
        ):
            require(pristine.latest() is None, "comparison state has already searched")
            pristine.db.backup(target)
    revised = branch
    with Ledger(revised) as task_log:
        require(
            task_log.latest() is None or (folder / (stage + ".json")).exists(),
            "check interrupted search",
        )
    args = ["recover", "--budget", 1, "--no-reduce", "--reuse"]
    if stage != "ordinary":
        args.append("--propagate")
    result = run_once(folder, stage, revised, *args)
    where = Path(result["directory"])
    proof = run_once(folder, stage + "-audit", revised, "audit", where / "report.json")
    require(proof["decision_replay"], "audit failed")
    report = read(where / "report.json")
    print(report["status"], report["tree"][:8], report["cost"]["test_processes"], flush=True)
    if result["status"] == "recovered":
        with Ledger(revised) as ledger:
            tree = ledger.ws.apply((where / "solution.patch").read_bytes())
            require(sha(tree) == report["tree"], "solution mismatch")
    elif (where / "next.json").exists() and result["status"] != "inconclusive":
        run_once(folder, stage + "-replay", revised, "reproduce", where / "next.json")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("public", "ordinary", "previous", "current"))
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    compare(args.out.resolve(), args.stage)


if __name__ == "__main__":
    main()
