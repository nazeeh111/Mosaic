"""Recompute a residual certificate using only public and independent observation tables."""

from __future__ import annotations

import argparse
import itertools
import math
import sqlite3
from contextlib import closing
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_fresh import RESULTS, read_gz, write

CASE = "14155"
OUTPUT = RESULTS / "refinement.json.gz"
EXTRA = "gate/bound"
DRIVER = ROOT / "fixtures/display.py"


def strip_measurements(report, state, *, diagnostics=False):
    """Bind public rows to execution records, omitting commands, logs and source code."""
    trace = []
    path = state / "mosaic.sqlite3"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        import json

        for r in report["trace"] + report["confirmations"]:
            (raw,) = db.execute(
                "select record from evidence where seq=? and tree=? and fingerprint=?",
                (r["evidence"], r["tree"], report["fingerprint"]),
            ).fetchone()
            event = json.loads(raw)
            require(
                sha(event) == r["record_digest"]
                and event["checks"] == r["checks"]
                and event["passed"] == r["passed"]
                and not r.get("contradiction"),
                "different evidence",
            )
            keep = {
                k: r[k]
                for k in (
                    "role",
                    "mask",
                    "evidence",
                    "tree",
                    "record_digest",
                    "passed",
                    "unknown",
                    "checks",
                    "cached",
                    "inherited",
                    "duration",
                )
                if k in r
            }
            keep["commands"] = 0 if r["cached"] else len(event["commands"])
            if diagnostics and r["passed"] is None and event["commands"]:
                last = event["commands"][-1]
                keep["failed_exit"] = last["exit"]
                # Keep the exception category without paths, source or traceback.
                if last["stderr"].rstrip().endswith("\nSyntaxError: invalid syntax"):
                    keep["exception"] = "SyntaxError"
            trace.append(keep)
        return trace


def pack(parent, versions):
    original = read(parent / "decision.json")
    report = read(parent / "state/results" / original["report"][:20] / "report.json")
    require(sha(report) == original["report"] and report["task"], "different public report")
    data = {
        "parent": {
            **{k: original[k] for k in ("report", "tree", "setup", "seconds", "audit", "patch")},
            "task": report["task"],
            "trace": strip_measurements(report, parent / "state"),
        },
        "versions": {},
    }
    for label, folder in versions.items():
        cert = read(folder / "certify.json")
        gate = cert["result"]
        update = gate["refinement"]
        require(
            Path(update.pop("state")).resolve() == (folder / "state").resolve(), "different state"
        )
        checks = read(folder / "gate.json")
        for name, cmd in checks["checks"].items():
            require(
                sha(Path(cmd[2]).read_bytes()) == sha(DRIVER.read_bytes()) and cmd[3] == name,
                "gate changed",
            )
        records = {}
        for mode in ("reuse", "fresh"):
            row = read(folder / (mode + ".json"))
            visible = row.pop("result")
            path = Path(visible["directory"])
            measured = read(path / "report.json")
            require(
                sha(measured)[:20] == path.name
                and measured["cost"] == visible["cost"]
                and measured["residual"] == visible["residual"],
                "wrong CLI result",
            )
            trace = strip_measurements(measured, folder / "state")
            records[mode] = {
                **row,
                **{
                    k: measured[k]
                    for k in (
                        "status",
                        "task",
                        "names",
                        "tree",
                        "patch_sha256",
                        "residual",
                        "invalid_observations",
                    )
                },
                "cost": {
                    k: measured["cost"][k]
                    for k in (
                        "test_processes",
                        "inherited_rejections",
                        "test_wall_seconds",
                        "recovery_model_calls",
                    )
                },
                "report": sha(measured),
                "trace": trace,
                "audit": read(folder / (mode + "-audit.json")),
            }
            live = folder / (mode + "-reproduce.json")
            if live.exists():
                records[mode]["reproduction"] = read(live)
        data["versions"][label] = {
            "calibration": read(folder / "controls.json"),
            "certificate": cert,
            "runs": records,
        }
    return data


def full(row):
    require(
        row["exit"] in (0, 1, 2)
        and all(
            type(row[n]) in (float, int) and math.isfinite(row[n]) and row[n] >= 0
            for n in ("cpu", "seconds")
        ),
        "invalid charge",
    )
    return row["result"]


def check(publication):
    public = read_gz(RESULTS / "fresh-search.json.gz")[CASE]["public"]
    parent = publication["parent"]
    earlier = parent["trace"]
    ids = [public["base"], *public["inputs"]]
    require([r["tree"] for r in earlier] == ids + [parent["tree"]] * 2, "missing original")
    for row in earlier:
        require(
            row["passed"] == public["measurements"][row["tree"]]["bits"]
            and row["commands"] == 1
            and not row["cached"],
            "public decision drift",
        )
    target = (1 << len(public["names"])) - 1
    passes = [r["tree"] for r in earlier[: len(ids)] if r["passed"] == target]
    require(len(passes) == 7 and passes[0] == parent["tree"], "original public selection")
    require(set(publication["versions"]) == {"earlier", "joined"}, "missing comparison")
    observed = None
    totals = {}
    for version, bundle in publication["versions"].items():
        calibration = bundle["calibration"]
        require(calibration["driver"] == sha(DRIVER.read_bytes()), "different driver")
        for key, want in (("negative", 1), ("positive", 0)):
            z = calibration["controls"][key]
            reference = read_gz(RESULTS / "fresh-grades.json.gz")[CASE][key]
            require(
                z["tree"] == reference["tree"] and z["exits"] == {"bound": want, "quotes": want},
                "control",
            )
        call = bundle["certificate"]
        gate = full(call)
        require(
            call["exit"] == 1
            and gate["status"] == "rejected"
            and not gate["passed"]
            and gate["task"] == parent["task"]
            and gate["report"] == parent["report"],
            "gate outcome",
        )
        rows = [gate["base"], *gate["inputs"], *gate["confirmations"]]
        require(
            [row["tree"] for row in rows]
            == [ids[0], *sorted(ids[1:]), parent["tree"], parent["tree"]],
            "gate scope",
        )
        results = {}
        for row in rows:
            checks = row["checks"]
            require(
                set(checks) == {"bound", "quotes"}
                and not row["error"]
                and all(type(v) is bool for v in checks.values())
                and row["passed"] == all(checks.values())
                and results.setdefault(row["tree"], checks) == checks,
                "unstable gate",
            )
        require(all(False in v.values() for v in results.values()), "independent success")
        if observed is None:
            observed = results
        require(observed == results, "different negative evidence")
        update = gate["refinement"]
        require(
            update["source"] == gate["report"]
            and update["checks"] == [EXTRA]
            and update["gate_names"] == {EXTRA: "bound"}
            and update["minimum_cardinality"]
            and update["blocked"] == sorted(passes)
            and all(not results[k]["bound"] for k in passes),
            "rejection set",
        )
        for mode, run in bundle["runs"].items():
            joined = version == "joined" and mode == "reuse"
            audit = full(run["audit"])
            require(
                audit["id"] == run["report"][:20]
                and audit["consistent"]
                and audit["decision_replay"]
                and audit["status"] == run["status"]
                and audit["task"] == run["task"] == update["task"],
                "audit",
            )
            require(run["names"] == [*public["names"], EXTRA], "contract")
            trace = run["trace"]
            records = [r for r in trace if "role" in r]
            require(
                [r["tree"] for r in records[: len(ids)]] == ids
                and all(r["role"] == "resolve" for r in records[len(ids) :]),
                "different replay",
            )
            require(
                len(trace) == len(records) + 2
                and all(r["tree"] == run["tree"] and not r["cached"] for r in trace[-2:]),
                "missing confirmation",
            )
            for r in trace:
                oid = r["tree"]
                original = public["measurements"][oid]
                checks = r["checks"]
                if r["passed"] is None:
                    require(original["bits"] is None and not checks, "unknown row")
                    continue
                expected = {**original.get("checks", {}), EXTRA: results[oid]["bound"]}
                if r["unknown"] == target + 1 and not joined:
                    expected.pop(EXTRA)
                require(checks == expected and False in checks.values(), "invented evidence")
                bits = sum(1 << i for i, n in enumerate(run["names"]) if checks.get(n))
                missing = sum(1 << i for i, n in enumerate(run["names"]) if n not in checks)
                require((bits, missing) == (r["passed"], r["unknown"]), "measurement masks")
                if joined and r.get("role") == "input":
                    origin = r["inherited"]
                    require(
                        origin["gate"] == update["gate_projection"]
                        and origin["report"] == parent["report"]
                        and origin.get("unavailable", False) == (original["bits"] is None),
                        "wrong projection",
                    )
            cost = run["cost"]
            require(
                cost["recovery_model_calls"] == 0
                and cost["test_processes"] == sum(r["commands"] for r in trace)
                and cost["inherited_rejections"] == sum(r["cached"] for r in trace)
                and math.isclose(cost["test_wall_seconds"], sum(r["duration"] for r in trace)),
                "cost",
            )
            if joined:
                require(
                    run["exit"] == 1
                    and run["status"] == "budget"
                    and not run["invalid_observations"],
                    "no diagnosis",
                )
                proof(records, run)
            else:
                require(
                    run["exit"] == 2
                    and run["status"] == "inconclusive"
                    and "reproduction" not in run
                    and sorted(run["invalid_observations"])
                    == sorted(k for k in ids if public["measurements"][k]["bits"] is None),
                    "earlier uncertainty",
                )
            totals[version, mode] = (
                cost["test_processes"],
                run["seconds"],
                run["cpu"],
                call["seconds"],
                call["cpu"],
                run["audit"]["seconds"],
            )
    return totals


def proof(records, run):
    gap = run["residual"]
    available = [r for r in records if r["passed"] is not None]
    names = run["names"]
    missing = gap["missing"]
    keep = set(gap["preserve"])
    require(
        gap["scope"] == "observed" and missing == [EXTRA] and keep == set(names[:-1]), "witness gap"
    )
    require(
        all(False in row["checks"].values() for row in available)
        and len(available) == len(records),
        "an unblocked possibility",
    )
    mask = {r["mask"]: r for r in available}
    witness = mask[gap["witness"]]
    require(
        witness["tree"] == run["tree"]
        and witness["unknown"] == 0
        and {k for k, v in witness["checks"].items() if v} == keep,
        "witness",
    )
    conflicts = set(gap["incompatible"])
    require(
        gap["core_minimum_cardinality"]
        and all(any(row["checks"].get(n) is False for n in conflicts) for row in available),
        "incompatibility",
    )
    # Even treating every unknown as a failure, all smaller sets are attainable.
    for sub in itertools.combinations(names, len(conflicts) - 1):
        require(any(all(r["checks"].get(n) is True for n in sub) for r in available), "optimality")
    for dropped in conflicts:
        example = mask[gap["drop_witnesses"][dropped]]
        require(all(example["checks"].get(n) for n in conflicts - {dropped}), "drop witness")
    replay = full(run["reproduction"])
    require(
        replay["status"] == "reproduced"
        and replay["checks"] == witness["checks"]
        and replay["report"] == run["report"][:20]
        and replay["tree"] == run["tree"]
        and replay["recovery_model_calls"] == 0,
        "failed reproduction",
    )
    (alternative,) = [r for r in available if r["checks"].get(EXTRA)]
    loss = sorted(n for n in keep if not alternative["checks"].get(n))
    contrast = replay["contrast"]
    require(
        contrast["lower"] == contrast["upper"] == len(loss)
        and contrast["alternative"]["tree"] == alternative["tree"]
        and sorted(contrast["alternative"]["losses"]) == loss,
        "alternative loss",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parent", type=Path)
    p.add_argument("--earlier", type=Path)
    p.add_argument("--joined", type=Path)
    p.add_argument("--file", type=Path, default=OUTPUT)
    args = p.parse_args()
    data = (
        pack(args.parent, {"earlier": args.earlier, "joined": args.joined})
        if args.parent
        else read_gz(args.file)
    )
    totals = check(data)
    if args.parent:
        write(args.file, data)
    for pair, t in totals.items():
        print(*pair, *(round(x, 2) for x in t))


if __name__ == "__main__":
    main()
