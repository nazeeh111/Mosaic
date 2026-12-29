"""Recount the strengthened hook experiment and every failed trial without importing Mosaic."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .rebuild_hooks import CASE, baselines
from .verify_alignment import PUBLIC, duration
from .verify_alignment_gate import OUTPUT as GRADES
from .verify_alignment_gate import folder, totals, verdict
from .verify_refinement import RESULTS, full, read_gz, strip_measurements, write

OUTPUT = RESULTS / "hook-moves.json.gz"
SCENARIOS = {
    "application_owned_flag",
    "blocking_check",
    "both_flags",
    "custom_options",
    "literal_target",
    "manual_api",
    "no_automatic_checks",
    "preexisting_stealth_flag",
    "skip_blocking_check",
}


def run_record(root, stage):
    command = read(root / (stage + ".json"))
    cli = command.pop("result")
    path = Path(cli["directory"])
    report = read(path / "report.json")
    require(
        sha(report)[:20] == path.name
        and cli["cost"] == report["cost"]
        and report["status"] == cli["status"],
        "CLI result mismatch",
    )
    if cli["status"] == "recovered":
        require(sha((path / "solution.patch").read_bytes()) == report["patch_sha256"], "patch")
    winner = str(report["winner"])
    keys = (
        "task",
        "tree",
        "budget",
        "attempts",
        "names",
        "status",
        "cost",
        "patch_sha256",
        "new_over_failed_pool",
        "cross_run_required",
        "propagation_version",
        "exhaustive",
    )
    result = {k: report.get(k) for k in keys}
    result.update(
        trace=strip_measurements(report, path.parents[1], diagnostics=True),
        report=sha(report),
        site=report.get("propagated", {}).get(winner),
        decision=report["trace"][-1]["decision"],
    )
    row = {**command, "result": result}
    if stage != "selection":
        row["audit"] = read(root / (stage + "-audit.json"))
    return row


def pack(ledger, grades, rerun=None):
    cert = read(ledger / "certificate.json")
    cert["result"]["refinement"].pop("state")
    rows = {n: run_record(ledger, n) for n in ("selection", "ordinary", "previous", "current")}
    if rerun:
        rows["pilot"] = rows["current"]
        rows["current"] = run_record(rerun, "current")
    return {
        "setup": read(ledger / "setup.json"),
        "snapshots": [read(ledger / f"snapshot-{i}.json") for i in range(2)],
        "certificate": cert,
        "ordinary-replay": read(ledger / "ordinary-replay.json"),
        "runs": rows,
        "grade": folder(grades),
    }


def compare_programs(data, pool, public):
    grade = read_gz(GRADES)["cases"][CASE]
    identity = grade["identity"]
    plan = identity["plan"]
    drivers = dict(identity["drivers"])
    for name in ("hook_grade", "rebuild_hooks", "fixtures/independent", "fixtures/overriding"):
        drivers[name] = sha((ROOT / (name + ".py")).read_bytes())
    require(data["drivers"] == drivers, "different comparison scripts")
    baselines = data["baselines"]
    archive, moves = baselines["archive"], baselines["moves"]
    roster = {
        k for f in ("sources", "expansion") for k in read(ROOT / (f + ".json"))["submissions"]
    }
    require(archive.keys() == roster and len(roster) == 30, "different cohort")
    require(set(moves) == {"move-0", "move-1"}, "single-worker baselines")
    for v in archive.values():
        require((v["status"] == "applied") == ("tree" in v and "syntax" in v), "missing result")
    require({e.get("tree") for e in archive.values()} >= set(pool["inputs"]), "missing donors")
    ids = {"base": pool["base"], "reference": grade["positive"]["tree"]}
    require(verdict(grade["positive"], plan) and not grade["positive"]["skipped"], "positive")
    require(verdict(grade["negative"], plan) is False, "negative")
    matches = {}
    measured = {k: v for k, v in data.items() if k not in ("drivers", "baselines", "rebuild")}
    for i, worker in enumerate(pool["inputs"]):
        name = f"move-{i}"
        move = moves[name]
        ids[name], ids[f"worker-{i}"] = move["tree"], worker
        require(move["source"] == worker and move["syntax"], "donor order")
        require(verdict(grade[worker], plan) is False, "worker already passes")
        matches[name] = {
            field: sorted(k for k, v in archive.items() if v.get(field) == move[field])
            for field in ("tree", "syntax")
        }
        for stage in ("upstream", "repeat-upstream", "public", "overriding"):
            r = measured[stage + "-" + name]
            require(r["tree"] == move["tree"] and r["patch"] == move["patch"], "wrong answer")
            if stage.endswith("upstream"):
                require(verdict(r, plan) and not r["skipped"], "upstream disagreement")
            else:
                names = public["names"] if stage == "public" else ["override"]
                require(r["checks"] == dict.fromkeys(names, True), "exposed checks")
    observations = {}
    for name, key in ids.items():
        stages = ["independent-"]
        if name == "reference" or name in moves:
            stages.append("repeat-independent-")
        for prefix in stages:
            row = measured[prefix + name]
            obs = row["scenarios"]
            require(
                row["tree"] == key
                and row["exit"] == 0
                and obs.keys() == SCENARIOS
                and observations.setdefault(name, obs) == obs,
                "unstable behavior",
            )
    for key in ("setup", "repeat-setup"):
        require(key in measured, "missing checkout")
    measured["first-setup"] = measured.pop("setup")
    charges = totals(measured)
    require(charges["executions"] == 17, "unexpected trials")
    differences = {
        n: sorted(k for k in obs if obs[k] != observations["reference"][k])
        for n, obs in observations.items()
    }
    regressions = {
        n: sorted(
            k
            for k in obs
            if observations["base"][k]["outcome"] == "returned" and obs[k]["outcome"] != "returned"
        )
        for n, obs in observations.items()
    }
    return matches, differences, regressions, dict(charges)


def check(data):
    original = read_gz(PUBLIC)[CASE]
    pool, public = original["identity"]["pool"], original["public"]
    setup = data["setup"]
    require(sha(pool) == setup["pool"] and duration(setup["seconds"]), "setup")
    for name in ("alignment.py", "overriding.py"):
        require(sha((ROOT / "fixtures" / name).read_bytes()) == setup["sources"][name], "driver")
    workers = pool["inputs"]
    require([full(r)["tree"] for r in data["snapshots"]] == workers, "different submissions")
    ids = [pool["base"], *workers]
    runs = data["runs"]
    parent = full(runs["selection"])
    gate = full(data["certificate"])
    ref = gate["refinement"]
    failures = [gate["base"], *gate["inputs"], *gate["confirmations"]]
    require(
        gate["report"] == ref["source"] == parent["report"]
        and [r["tree"] for r in failures] == ids + [workers[0]] * 2
        and all(
            r["checks"] == {"override": False}
            and not r["passed"]
            and not r["error"]
            and duration(r["seconds"])
            for r in failures
        )
        and gate["status"] == "rejected"
        and ref["blocked"] == workers
        and ref["checks"] == ["override"]
        and ref["minimum_cardinality"]
        and ref["inherited_rejections"] == 2,
        "different gate",
    )
    stages = {
        "selection": ("selected", 0, None, 5),
        "ordinary": ("exhausted", 1, None, 6),
        "previous": ("inconclusive", 2, 5, 7),
        "current": ("recovered", 0, 6, 8),
    }
    if "pilot" in runs:
        stages["pilot"] = stages["current"]
    require(stages.keys() == runs.keys(), "missing search")
    move = data["grade"]["baselines"]["moves"]["move-0"]
    for k, (status, code, version, processes) in stages.items():
        row = runs[k]
        result = full(row)
        public_only = k == "selection"
        success = status == "recovered"
        names = public["names"] + ([] if public_only else ["override"])
        cost = result["cost"]
        require(
            result["status"] == status
            and row["exit"] == code
            and result["propagation_version"] == version
            and result["names"] == names
            and result["budget"] == int(not public_only)
            and result["attempts"] == int(version is not None)
            and cost["test_processes"] == processes
            and cost["recovery_model_calls"] == 0
            and cost["total_agent_usd"] is None
            and cost["agent_elapsed_seconds"] is None
            and cost["inherited_rejections"] == (0 if public_only else 2),
            "search protocol",
        )
        trace = result["trace"]
        confirmed = move["tree"] if success else workers[0]
        require(
            result["tree"] == confirmed
            and len(trace) == 5 + result["attempts"]
            and [r["tree"] for r in trace[:3]] == ids
            and [r["tree"] for r in trace[-2:]] == [confirmed] * 2
            and sum(r["commands"] for r in trace) == processes,
            "changed trial",
        )
        for i, r in enumerate(trace):
            cache = not public_only and i in (1, 2)
            require(r["cached"] is cache and duration(r["duration"]), "cache")
            if cache:
                require(
                    r["inherited"]
                    == {"report": parent["report"], "gate": ref["gate_projection"], "position": i}
                    and r["commands"] == 0,
                    "inheritance",
                )
            if k == "previous" and i == 3:
                require(
                    r["passed"] is None
                    and not r["checks"]
                    and r["commands"] == 1
                    and r.get("failed_exit") == 2
                    and r.get("exception") == "SyntaxError",
                    "missing exception evidence",
                )
                continue
            checks = dict.fromkeys(names, True)
            if r["tree"] in ids:
                checks.update(public["observations"][r["tree"]]["checks"])
                if not public_only:
                    checks["override"] = False
            require(
                r["checks"] == checks
                and not r["unknown"]
                and r["passed"] == sum(1 << j for j, n in enumerate(names) if checks[n])
                and r["commands"] == (0 if cache else 1 if public_only else 2),
                "measurements",
            )
        if public_only:
            continue
        audit = full(row["audit"])
        require(
            audit["id"] == result["report"][:20]
            and audit["consistent"]
            and audit["task"] == result["task"] == ref["task"]
            and audit["decision_replay"]
            and audit["status"] == status,
            "decision replay",
        )
        if success:
            site = result["site"]
            require(
                site["kind"] == result["decision"]["arm"] == "hook"
                and site["origins"] == [1]
                and site["support"] == [1, 2]
                and result["decision"]["voters"] == [1, 2]
                and audit["contributors"]
                == {"by_run": {"submitted-0": ["1"]}, "minimum_cardinality": True}
                and trace[3]["tree"] == confirmed
                and result["new_over_failed_pool"]
                and result["cross_run_required"] is False
                and move["patch"] == result["patch_sha256"],
                "move or attribution",
            )
    replay = full(data["ordinary-replay"])
    require(
        replay["status"] == "reproduced"
        and replay["missing"] == ["override"]
        and replay["report"] == full(runs["ordinary"])["report"][:20]
        and replay["preserve"] == public["names"]
        and replay["scope"] == "enumerated"
        and replay["test_processes"] == 2
        and not replay["recovery_model_calls"],
        "handoff",
    )
    return compare_programs(data["grade"], pool, public)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, nargs=2, metavar=("LEDGER", "GRADES"))
    p.add_argument("--rerun", type=Path)
    p.add_argument("--rebuild", type=Path)
    p.add_argument("--file", type=Path, default=OUTPUT)
    args = p.parse_args()
    data = pack(*args.pack, args.rerun) if args.pack else read_gz(args.file)
    results = check(data)
    if args.rebuild:
        original = read_gz(PUBLIC)[CASE]["identity"]["pool"]
        _, by_worker = baselines(args.rebuild, original)
        require(data["grade"]["baselines"] == by_worker, "archive drift")
    if args.pack:
        write(args.file, data)
    print("setup", data["setup"]["seconds"], "CPU unknown")
    for name, row in {
        **dict(enumerate(data["snapshots"])),
        "certificate": data["certificate"],
        **data["runs"],
        "replay": data["ordinary-replay"],
    }.items():
        print(
            name, *(round(row[x] + row.get("audit", {}).get(x, 0), 2) for x in ("seconds", "cpu"))
        )
    for label, value in zip(
        ("matches", "differences", "lost returns", "cost"), results, strict=True
    ):
        print(label, value)


if __name__ == "__main__":
    main()
