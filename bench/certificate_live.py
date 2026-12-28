"""Timed CLI replay on preselected splits of three historical issues."""

from __future__ import annotations

import argparse
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .certificate_study import minimum
from .native import HERE, python
from .probes import NAMES
from .sources import CASES, DATA, build_pool, candidates, manifest, prepare, unpack
from .study import atomic
from .verify_transfer import RESULTS, require, rows

PREVIOUS = "ab137324a64dad0db81d262701ef5b4d64df085c"
EARLY = {"1142": 10, "5414": 5, "14248": 57}
ROW = "ae66de619b52ecc3cc3b2bb03f7b7f19d4a3e346"


def sources(case, folder):
    pin = manifest()
    prepare(pin, case)
    task = pin["tasks"][case]
    study = "transfer" if case == "14248" else "production"
    prior = next(r for r in rows(RESULTS / (study + ".jsonl")) if r["instance"] == task["id"])
    repo = folder / "source"
    if not repo.exists():
        unpack(case, repo, include_tests=False)
    pool = candidates(pin, [case])[case]
    base, trees = build_pool(case, repo, pool)
    ids = {k: v["tree"] for k, v in prior["pool"].items() if "tree" in v}
    require(digest(base) == prior["base"], "base drift")
    require({name: digest(t) for name, t in trees.items()} == ids, "different input pool")
    if not (repo / ".git").exists():
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "-f", ".")
        git(repo, "-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-qm", case)
    require(not git(repo, "status", "--porcelain"), "source tree changed")
    known = {v["tree"]: v["bits"] for v in prior["probes"]}
    values = {key: known[key] for key in [prior["base"], *ids.values()]}
    return repo, task, trees, values


def contract(case, task):
    commands = {}
    late = []
    for i, label in enumerate(NAMES[case]):
        name = f"{i}-{label}"
        commands[name] = [
            python(case),
            "-IB",
            str(HERE / "one_check.py"),
            case,
            str(i),
            str(DATA / "deps"),
        ]
        if not EARLY[case] & (1 << i):
            late.append(name)
    return {
        "goal": "Restore the failing behavior and preserve all observed successes.",
        "version": 1,
        "paths": CASES[case],
        "checks": commands,
        "defer": late,
        "timeout": 900,
        "epoch": digest(
            [
                task["archive"],
                *(
                    digest((HERE / n).read_bytes())
                    for n in ("probes.py", "expansion_checks.py", "deps.json")
                ),
            ]
        ),
    }


def cli(code, state, *args, expected):
    cmd = [sys.executable, "-B", "-m", "mosaic", "--state", state, *args]
    start = time.monotonic()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    run = subprocess.run(cmd, cwd=code, capture_output=True, check=False)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    seconds = time.monotonic() - start
    cpu = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
    if run.returncode != expected:
        raise ValueError((run.returncode, run.stderr[-400:], run.stdout[-500:]))
    return json.loads(run.stdout), {"seconds": seconds, "cpu": cpu}


def collect(code, state, result, table, spec):
    require(result["status"] == "budget" and not result["winner"], "unexpected success")
    require(result["attempts"] == 0 and not result["exhaustive"], "wrong search")
    output = [*result["trace"], *result["confirmations"]]
    require(len(result["confirmations"]) == 2, "missing confirmation")
    names = result["names"]
    target = (1 << len(names)) - 1
    merged = {}
    processes = 0
    for row in output:
        key = row["tree"]
        expected = table[key]
        require(row["passed"] is not None and not row["cached"], "invalid measurement")
        require(row["passed"] == expected & ~row.get("unknown", 0), "changed check outcome")
        unknown = row.get("unknown", 0)
        if row.get("role") == "resolve":
            prior = merged[key]["unknown"]
            require(prior != unknown and not unknown & ~prior, "resolution made no progress")
            processes += (prior ^ unknown).bit_count()
        else:
            processes += len(names) - unknown.bit_count()
        merged[key] = row
    require(processes == result["cost"]["test_processes"], "unaccounted process")
    require(set(merged) == set(table), "missing inputs")
    summary = result["residual"]
    require(summary["core_minimum_cardinality"], "unproved")
    core = sum(1 << names.index(k) for k in summary["incompatible"])
    n = minimum(table, len(names))
    require(n == core.bit_count() and all(core & ~x for x in table.values()), "wrong size")
    require(
        table[result["tree"]].bit_count() == max(x.bit_count() for x in table.values()), "witness"
    )
    require(all(v != target for v in table.values()), "unexpected answer")
    with Ledger(state) as log:
        require(log.ws.spec == spec, "different contract")
        for row in output:
            raw = log.evidence(row["tree"], result["fingerprint"], row)
            require(not raw["error"], "unusable outcome")
    path = state / "results" / digest(result)[:20] / "report.json"
    checked, cost = cli(code, state, "audit", path, expected=0)
    require(checked["decision_replay"] and checked["consistent"], "inconsistent replay")
    return {
        "report": digest(result),
        "witness": result["tree"],
        "patch": result["patch_sha256"],
        "residual": summary,
        "audit": cost,
        "rows": [
            [r.get("role", "confirm"), r["tree"], r["passed"], r.get("unknown", 0)] for r in output
        ],
        "cost": {
            k: result["cost"][k]
            for k in (
                "recovery_model_calls",
                "test_processes",
                "test_wall_seconds",
                "resolutions",
                "deferred_commands",
                "total_agent_usd",
            )
        },
    }


def run(case, root, old, selective=False):
    folder = root / case
    t = time.monotonic()
    repo, task, trees, table = sources(case, folder)
    spec = contract(case, task)
    identity = digest(
        [
            task,
            table,
            spec,
            ROW if selective else PREVIOUS,
            {p.name: digest(p.read_bytes()) for p in sorted((HERE.parent / "mosaic").glob("*.py"))},
        ]
    )
    run_file = folder / "config.json"
    if not run_file.exists():
        atomic(run_file, {"identity": identity, "setup_seconds": time.monotonic() - t})
    config = json.loads(run_file.read_bytes())
    require(config["identity"] == identity, "changed experiment")
    trials = []
    control, treatment = ("row", "targeted") if selective else ("original", "both")
    for index, arm in enumerate((control, treatment, treatment, control)):
        start = time.monotonic()
        code = old if arm == control else HERE.parent
        state = folder / f"{index}-{arm}"
        result_path = folder / (state.name + ".json")
        if not result_path.exists():
            if (state / "mosaic.sqlite3").exists():
                raise ValueError(
                    "partial state found. Inspect it and use a new --root for a fresh block"
                )
            with Ledger(state, repo, spec) as log:
                for name, tree in trees.items():
                    log.record(name, "terminal", tree)
            setup = time.monotonic() - start
            print(case, state.name, "prepared", round(setup, 2), flush=True)
            out, charge = cli(code, state, "recover", "--budget", "0", expected=1)
            result = json.loads((Path(out["directory"]) / "report.json").read_bytes())
            measured = collect(code, state, result, table, spec)
            atomic(result_path, dict(measured, arm=arm, setup_seconds=setup, recover=charge))
        trial = json.loads(result_path.read_bytes())
        report = state / "results" / trial["report"][:20] / "report.json"
        require(digest(json.loads(report.read_bytes())) == trial["report"], "different report")
        print(case, state.name, trial["cost"]["test_processes"], trial["recover"], flush=True)
        trials.append(trial)
    require(len({t["witness"] for t in trials}) == 1, "choice changed")
    record = {
        "case": case,
        "base": task["base"],
        "early": EARLY[case],
        "table": table,
        "names": list(spec["checks"]),
        "setup_seconds": config["setup_seconds"],
        "trials": trials,
    }
    atomic(folder / "summary.json", record)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--original",
        type=Path,
        required=True,
        help="clean control checkout (v0.1.0 or ae66de6 for --selective)",
    )
    p.add_argument("--root", type=Path)
    p.add_argument(
        "--selective",
        action="store_true",
        help="compare against the two-bound scheduler at ae66de6",
    )
    p.add_argument("cases", nargs="*")
    args = p.parse_args()
    old = args.original.resolve()
    root = args.root or DATA / ("cells-live" if args.selective else "certificates")
    require(
        git(old, "rev-parse", "HEAD").decode().strip() == (ROW if args.selective else PREVIOUS),
        "unexpected version",
    )
    require(not git(old, "status", "--porcelain"), "dirty comparison checkout")
    for case in args.cases or EARLY:
        require(case in EARLY, "unknown case")
        run(case, root.resolve(), old, args.selective)


if __name__ == "__main__":
    main()
