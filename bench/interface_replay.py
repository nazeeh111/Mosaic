"""Exercise the installed interfaces on an isolated Git reconstruction of the two issues."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .evidence import read
from .expand import pin
from .native import HERE, apply_bytes, python, upstream_diff
from .probes import NAMES
from .propagation import FOCUS
from .sources import CASES, DATA, candidates, manifest, prepare, unpack
from .study import atomic


def replay(case, study, dest):
    lock = manifest(expanded=True)
    prepare(lock, case)
    scores = read(study / "score.json")
    pool = read(study / "pool.json")
    choices = candidates(lock, [case])[case]
    files = CASES[case]
    package = files[0].split("/")[0]
    root = (dest / "repo").resolve()
    state = (dest / "initial").resolve()
    newer = (dest / "revised").resolve()
    dest.mkdir(parents=True, exist_ok=True)
    ref = (study / "matched/reference-0.json").resolve()
    if digest(read(ref)["data"]) != read(study / "grids.json")["results"]["reference"][0]["digest"]:
        raise ValueError("changed comparison data")

    def script(name):
        return str((HERE / (name + ".py")).resolve())

    task = {
        "version": 1,
        "paths": files,
        "support": [package],
        "timeout": 600,
        "goal": "Satisfy the published issue contract.",
        "probe": {
            "argv": [
                python(case),
                "-s",
                "-S",
                "-B",
                script("interface_grid"),
                case,
                ".",
                str(DATA / "deps"),
                "probe",
                script("probes"),
                script("expansion_checks"),
            ],
            "names": NAMES[case],
        },
    }
    gate = {
        **task,
        "support": [package, "tests"] if case == "15103" else [package],
        "probe": {
            "argv": [
                python(case),
                "-s",
                "-S",
                "-B",
                script("interface_gate"),
                case,
                str(DATA / "deps"),
                str(ref),
                script("oracle"),
                script("interface_grid"),
                script("expanded_edges"),
            ],
            "names": ["upstream", "upstream_and_grid"],
        },
    }
    pin(
        dest / "inputs.json",
        {
            "version": scores["version"],
            "control": digest(ref.read_bytes()),
            "scripts": {
                n: digest(Path(script(n)).read_bytes())
                for n in (
                    "interface_gate",
                    "interface_grid",
                    "interface_replay",
                    "expanded_edges",
                    "oracle",
                    "probes",
                    "expansion_checks",
                )
            },
        },
    )
    pin(dest / "task.json", task)
    pin(dest / "gate.json", gate)
    if not (root / ".git").exists():
        unpack(case, root)
        apply_bytes(root, upstream_diff(case, True))
        git(root, "init", "-q", "-b", "fixture")
        git(root, "add", "--force", "--", *gate["support"])
        git(
            root,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=local@example.org",
            "commit",
            "-qm",
            "Pinned package with upstream test changes",
        )
    source = {p: git(root, "show", f"HEAD:{p}").decode() for p in files}
    if digest(source) != scores["base"] or git(
        root, "status", "--porcelain", "--untracked-files=no"
    ):
        raise ValueError("test reconstruction drift")

    def cli(where, label, *args, codes=(0,)):
        path = dest / (label + ".json")
        cmd = [sys.executable, "-B", "-m", "mosaic", "--state", str(where), *map(str, args)]
        if not path.exists():
            start = time.monotonic()
            p = subprocess.run(cmd, capture_output=True, timeout=5400, check=False)
            if p.returncode not in codes:
                raise ValueError(
                    (label, p.returncode, p.stderr.decode()[-1600:], p.stdout.decode()[-800:])
                )
            atomic(
                path,
                {
                    "command": digest(cmd),
                    "wall": time.monotonic() - start,
                    "result": json.loads(p.stdout),
                    "exit": p.returncode,
                },
            )
        event = read(path)
        if event["command"] != digest(cmd) or event["exit"] not in codes:
            raise ValueError("different replay")
        return event["result"]

    if not (state / "mosaic.sqlite3").exists():
        cli(state, "init", "init", dest / "task.json", "--repo", root)
    with Ledger(state) as ledger:
        if ledger.ws.spec != task or ledger.ws.base != source:
            raise ValueError("different task")
        before = {s["run"]: s["tree"] for s in ledger.snapshots()}
    wanted = {n: data["tree"] for n, data in pool.items() if "tree" in data}
    if not before.items() <= wanted.items():
        raise ValueError("changed donor pool")
    for i, name in enumerate(wanted):
        if name not in before:
            payload = choices[name]["patch"].encode()
            if digest(payload) != pool[name]["sha256"]:
                raise ValueError("changed input")
            path = dest / f"input-{i}.patch"
            path.write_bytes(payload)
            if (
                cli(state, "snapshot-" + str(i), "snapshot", name, "--patch", path)["tree"]
                != wanted[name]
            ):
                raise ValueError("import mismatch")
    results = []
    initial_report = None
    for stage, where in [("initial", state), ("revised", newer)]:
        if stage == "revised":
            if case != "15103":
                break
            if initial_report is None:
                raise ValueError("missing initial decision")
            extra = {
                "empty-id": [
                    python(case),
                    "-s",
                    "-S",
                    "-B",
                    script("interface_grid"),
                    case,
                    ".",
                    str(DATA / "deps"),
                    "empty",
                ]
            }
            pin(dest / "added.json", extra)
            if not (where / "mosaic.sqlite3").exists():
                cli(
                    state,
                    "extend",
                    "extend",
                    initial_report,
                    "--checks",
                    dest / "added.json",
                    "--to",
                    where,
                )
        with Ledger(where) as ledger:
            if {s["run"]: s["tree"] for s in ledger.snapshots()} != wanted:
                raise ValueError("different donors")
            latest = ledger.latest()
        if not latest:
            cli(
                where,
                stage + "-solve",
                "recover",
                "--propagate",
                "--reuse",
                "--budget",
                12,
                "--seed",
                378,
            )
        with Ledger(where) as ledger:
            folder = ledger.state / "results" / ledger.latest()
            report_path = folder / "report.json"
            report = ledger.report(folder.name)
            if report["status"] != "recovered" or not report["new_over_failed_pool"]:
                raise ValueError("no confirmed repair")
            if report["fingerprint"] != ledger.ws.fingerprint():
                raise ValueError("stale check environment, use a new replay directory")
            if stage == "initial":
                initial_report = report_path
                if scores["methods"][0]["solution"] != report["tree"]:
                    raise ValueError("mismatched first decision")
        audited = cli(where, stage + "-audit", "audit", report_path)
        if not audited["consistent"] or not audited["decision_replay"]:
            raise ValueError("missing replay")
        verdict = cli(
            where,
            stage + "-certify",
            "certify",
            report_path,
            "--gate",
            dest / "gate.json",
            codes=(0, 1),
        )
        if verdict["report"] != digest(report) or verdict["status"] == "inconclusive":
            raise ValueError("invalid certificate")
        results.append(
            {
                "stage": stage,
                "patch": report["patch_sha256"],
                "tree": report["tree"],
                "first": report["first_hit"],
                "queries": report["attempts"],
                "cost": report["cost"],
                "audit": audited,
                "gate": verdict,
                "seconds": report["wall_seconds"],
            }
        )
        print(case, stage, report["first_hit"], verdict["status"], report_path, flush=True)
    times = {p.stem: read(p)["wall"] for p in dest.glob("*.json") if "command" in read(p)}
    atomic(
        dest / "outcomes.json",
        {
            "case": case,
            "git": git(root, "rev-parse", "HEAD").decode().strip(),
            "times": times,
            "results": results,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=FOCUS)
    p.add_argument("--study", type=Path, default=DATA / "propagation")
    p.add_argument("--out", type=Path, default=DATA / "interfaces")
    args = p.parse_args()
    replay(args.case, args.study / args.case, args.out / args.case)
