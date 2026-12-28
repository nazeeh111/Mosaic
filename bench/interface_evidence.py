"""Validate sealed decisions and charges before exporting source-free comparison records."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from mosaic.audit import audit
from mosaic.ledger import Ledger
from mosaic.workspace import canonical, digest

from .compare_extension import ARMS
from .evidence import read
from .propagation import FOCUS
from .sources import DATA


def require(condition, message):
    if not condition:
        raise ValueError(message)


def subset(record, *fields):
    return {k: record[k] for k in fields}


def certified(receipt, tree, base, pool):
    require(
        receipt["base"]["tree"] == base and receipt["base"]["passed"] is False, "negative control"
    )
    require(
        {r["tree"] for r in receipt["inputs"]} == pool
        and all(r["passed"] is False for r in receipt["inputs"]),
        "failed pool",
    )
    runs = receipt["confirmations"]
    require(
        len(runs) == 2 and all(r["tree"] == tree and r["error"] is None for r in runs),
        "repeat identity",
    )
    success = all(r["passed"] for r in runs)
    require(
        receipt["new_over_failed_pool"] == receipt["passed"] == success
        and tree not in pool | {base},
        "novelty",
    )
    return success


def report(folder, hash_id):
    with Ledger(folder) as ledger:
        data = ledger.report(hash_id[:20])
        require(digest(data) == hash_id, "wrong CLI report")
        status = audit(ledger, folder / "results" / hash_id[:20] / "report.json")
        require(status["decision_replay"] and status["consistent"], "offline replay")
        return data


def pack_case(case, study, cli):
    folder = study / case
    data = read(folder / "score.json")
    require(digest(read(folder / "identity.json")) == data["version"], "wrong implementation")
    initial = read(folder / "calibration.json")
    base = data["base"]
    require(initial["eligible"] and initial["base"] == base, "wrong calibration")
    pool = {n: r["tree"] for n, r in read(folder / "pool.json").items() if "tree" in r}
    inputs = set(pool.values())
    records = data["probes"]
    gates = data["gates"]
    keys = sorted(records)
    require(
        data["all_failed"] and all(not gates[k]["passed"] for k in inputs | {base}), "passing input"
    )
    # Retain the distinct measurements and a list of indices per policy.
    modes = {}
    grid = read(folder / "grids.json")
    for row, sealed in zip(data["methods"], read(folder / "sealed.json"), strict=True):
        require(subset(row, *sealed) == sealed, "decision changed after grading")
        name = row["method"] + ("-expanded" if row["expanded"] else "-original")
        trace = row["trace"]
        ids = [q["tree"] for q in trace]
        require(
            len(ids) == len(set(ids))
            and all(records[q["tree"]]["bits"] == q["passed"] for q in trace),
            "trace identity",
        )
        times = sum(records[k]["seconds"] for k in ids) + row.get("planner_seconds", 0)
        require(math.isclose(times, row["seconds"]), "search charges")
        if row["method"] != "delete":
            require(
                inputs | {base} == {q["tree"] for q in trace if q["role"] in {"base", "input"}},
                "different budget inputs",
            )
            require(
                len(ids) == len(inputs) + 1 + row["attempts"] and row["attempts"] <= 12,
                "budget exceeded",
            )
        answer = row["solution"]
        grades = [gates[k] for k in inputs | {base}]
        if answer:
            require(
                answer in ids and answer not in inputs | {base} and records[answer]["bits"] == 63,
                "bad nomination",
            )
            check = gates[answer]
            require(
                check["patch"] == digest((folder / (answer + ".patch")).read_bytes()),
                "changed patch",
            )
            grades.append(check)
            if check["passed"]:
                require(check["repeat"]["passed"], "unstable gate")
                grades.append(check["repeat"])
            require(len(grid["results"][answer]) == 2, "incomplete grid")
        require(
            math.isclose(sum(x["seconds"] for x in grades), row["audit_seconds"]), "gate charges"
        )
        cpu = sum(records[k]["cpu"] for k in ids) + sum(x["cpu"] for x in grades)
        require(math.isclose(cpu, row["audited_cpu"]), "CPU charges")
        modes[name] = {
            **subset(
                row,
                "attempts",
                "first_hit",
                "status",
                "solution",
                "seconds",
                "audit_seconds",
                "audited_cpu",
                "planner_cpu",
            ),
            "probes": [keys.index(k) for k in ids],
            "grade_calls": len(grades),
            "upstream": bool(answer and gates[answer]["passed"]),
            "wide": bool(
                answer
                and gates[answer]["passed"]
                and all(not r["differences"] for r in grid["results"][answer])
            ),
        }
    for key, checks in grid["results"].items():
        for j, entry in enumerate(checks):
            ref = read(folder / "matched" / f"reference-{j}.json")["data"]
            candidate = read(folder / "matched" / f"{key}-{j}.json")["data"]
            differences = [
                i
                for i, (left, right) in enumerate(zip(ref, candidate, strict=True))
                if left != right
            ]
            require(
                len(ref) == grid["count"]
                and digest(candidate) == entry["digest"]
                and differences == entry["indices"]
                and len(differences) == entry["differences"],
                "grid comparison",
            )
    live = read(cli / case / "outcomes.json")
    for stage in live["results"]:
        verdict = stage["gate"]
        raw = report(cli / case / stage["stage"], verdict["report"])
        require(
            (raw["tree"], raw["patch_sha256"], raw["cost"])
            == (stage["tree"], stage["patch"], stage["cost"]),
            "CLI output",
        )
        certified(verdict, raw["tree"], base, inputs)
        stage["cross_run_required"] = raw["cross_run_required"]
        stage["donors"] = raw["donors"]
        if stage["stage"] == "initial":
            require(stage["tree"] == modes["adaptive-expanded"]["solution"], "different winner")
    return {
        "version": data["version"],
        "inputs": pool,
        "base": base,
        "elapsed": data["elapsed"],
        "controls": {
            phase: {
                kind: subset(r, "cpu", "seconds", "bits" if phase == "probe" else "passed")
                for kind, r in initial[phase].items()
            }
            for phase in ("probe", "oracle")
        },
        "probes": [
            {"tree": key, **subset(records[key], "cpu", "seconds", "patch", "bits")} for key in keys
        ],
        "gates": {
            key: {k: v for k, v in value.items() if k != "tail"} for key, value in gates.items()
        },
        "decisions": modes,
        "wider": grid,
        "cli": live,
        "original_usd": None,
        "original_seconds": None,
        "recovery_calls": 0,
    }


def pack_retry(folder, case):
    trials = read(folder / "sealed.json")
    checks = read(folder / "grades.json")
    origin = case["cli"]["results"][0]["gate"]["report"]
    require(
        set(trials) == {m + "-" + f for m in ARMS for f in ("expanded", "original")},
        "missing retry",
    )
    require(
        set(checks) == {name for name, row in trials.items() if row["first"] is not None},
        "incomplete grade",
    )
    for name, row in trials.items():
        raw = report(folder / name, row["report"])
        require(
            row["source"] == origin and row["attempts"] == raw["attempts"] <= 12, "retry conditions"
        )
        require(
            row["trials"]
            == [
                [r["tree"], r["role"], r["passed"], r["unknown"], r["cached"]] for r in raw["trace"]
            ],
            "trial drift",
        )
        require(
            row["cost"] == raw["cost"]
            and row["tree"] == raw["tree"]
            and row["patch"] == raw["patch_sha256"],
            "changed outcome",
        )
        if name in checks:
            result = checks[name]["receipt"]
            require(result["report"] == row["report"], "gate identity")
            certified(result, row["tree"], case["base"], set(case["inputs"].values()))
        else:
            require(
                row["residual"] == subset(raw["residual"], "missing", "preserve", "scope"),
                "handoff",
            )
        row["total"] = {
            t: sum(row[k][t] for k in ("extension", "search", "audit_and_handoff"))
            + checks.get(name, {}).get(t, 0)
            for t in ("cpu", "wall")
        }
    return {"controls": read(folder / "controls.json"), "methods": trials, "gates": checks}


def pack(study, cli, retry):
    screen = read(study / "screen.json")
    cases = {case: pack_case(case, study, cli) for case in FOCUS}
    require(
        len(screen) == 20 and {n for n, s in screen.items() if s["candidates"]} == set(FOCUS),
        "scope drift",
    )
    for case in FOCUS:
        require(
            screen[case]["first"] == cases[case]["decisions"]["adaptive-expanded"]["solution"],
            "first proposal",
        )
    return {"screen": screen, "cases": cases, "retry": pack_retry(retry, cases["15103"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, default=DATA / "propagation")
    parser.add_argument("--cli", type=Path, default=DATA / "interfaces")
    parser.add_argument("--retry", type=Path, default=DATA / "extended")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    records = pack(args.study, args.cli, args.retry)
    with args.out.open("x", encoding="utf-8") as stream:
        stream.write(canonical(records) + "\n")
    require(json.loads(args.out.read_bytes()) == records, "export mismatch")
    print(
        "Verified",
        len(records["screen"]),
        "pools and",
        len(records["retry"]["methods"]),
        "contract retries",
        digest(records),
    )
