"""Verify the finite search, the minimum tradeoff and a separate two-page execution."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import sqlite3
from collections import Counter
from pathlib import Path

from .evidence import read, require, sha
from .reader_check import (
    ARCHIVE,
    BASE,
    CASE,
    FIXTURE,
    GOLD,
    HERE,
    NAMES,
    ORIGINAL,
    layout,
    rebuild,
    universe,
)


def collect(report, root, second, replay):
    plan = layout(report)
    render = rebuild(root, plan)
    gates = {}
    pin = sha(
        [plan, sha(FIXTURE.read_bytes()), {"base": BASE, "submitted": ORIGINAL, "control": GOLD}]
    )
    for line in second.read_text().splitlines():
        m, t, result, p = json.loads(line)
        require(p == pin and m not in gates and sha(render(m)) == t, "unexpected second execution")
        gates[m] = (t, result)
    require(gates.keys() == universe(plan), "independent trials incomplete")
    trace = report["trace"]
    require(
        report["status"] == "exhausted"
        and report["exhaustive"]
        and report["winner"] is None
        and report["names"] == NAMES
        and report["method"] == "smallest"
        and not report["invalid_observations"],
        "incomplete search",
    )
    require(
        [r["role"] for r in trace] == ["base", "input"] + ["search"] * 3070, "input attribution"
    )
    require(
        len(report["confirmations"]) == 2
        and all(
            r["tree"] == gates[0][0] and r["passed"] == 2 and not r["cached"]
            for r in report["confirmations"]
        ),
        "missing witness repeat",
    )
    pairs = replay["pair"]
    require(
        replay["report"] == sha(report)[:20]
        and replay["task"] == report["task"]
        and replay["status"] == "reproduced"
        and replay["scope"] == "enumerated"
        and replay["checks"] == dict(zip(NAMES, [False, True], strict=True))
        and replay["test_processes"] == 3
        and not replay["recovery_model_calls"],
        "missing live reproduction",
    )
    events = {r["evidence"]: r for r in [*trace, *report["confirmations"]]}
    require(len(events) == 3074, "reused observation ID")
    receipts = {
        replay["evidence"]: replay["tree"],
        **{pairs[k]["evidence"]: pairs[k]["tree"] for k in ["before", "after"]},
    }
    require(len(receipts) == 3 and min(receipts) > max(events), "not a fresh comparison")
    costs = Counter()
    observed = {}
    db = root / "reader-state/mosaic.sqlite3"
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as con:
        require(con.execute("pragma quick_check").fetchone() == ("ok",), "inconsistent ledger")
        for seq, tree, fingerprint, blob in con.execute(
            "select seq,tree,fingerprint,record from evidence where seq <= ? order by seq",
            (max(receipts),),
        ):
            record = json.loads(blob)
            (command,) = record["commands"]
            flags = record["checks"]
            score = record["passed"]
            require(
                command["exit"] == 0
                and command["status"] == "exit"
                and not command["truncated"]
                and not record["error"]
                and not record.get("unknown")
                and json.loads(command["stdout"]) == flags
                and set(flags) == set(NAMES)
                and all(type(v) is bool for v in flags.values())
                and sum(int(flags[n]) << j for j, n in enumerate(NAMES)) == score,
                "invalid check",
            )
            errors = command["stderr"].splitlines()
            require(
                not errors or errors in [["NameError"] * 2, ["NoMethodError"] * 2],
                "unexpected exception",
            )
            result = (score, errors[0] if errors else None)
            require(observed.setdefault(tree, result) == result, "contradictory observation")
            current = fingerprint == report["fingerprint"]
            if seq in events:
                row = events.pop(seq)
                require(
                    current
                    and row["tree"] == tree
                    and row["record_digest"] == sha(record)
                    and row["passed"] == score
                    and not row.get("unknown")
                    and not row.get("error"),
                    "evidence changed",
                )
                phase = "cached" if row["cached"] else "new"
            elif seq in receipts:
                require(current and receipts.pop(seq) == tree, "reproduction changed")
                phase = "replay"
            else:
                phase = "previous" if current else "other_environment"
            costs[phase] += 1
            costs[phase + "_s"] += record["elapsed"]
    require(not receipts and not events and len(observed) == len(gates), "missing evidence")
    native = []
    trials = []
    for r in trace:
        m = r["mask"]
        oid, test = gates[m]
        require(oid == r["tree"], "reconstructed program differs")
        if test not in native:
            native.append(test)
        trials.append([m, oid, *observed[oid], native.index(test), r["cached"]])
    summary = {k: pairs[k] for k in ["add", "remove", "gains", "losses", "check"]}
    for key in ("before", "after"):
        row = pairs[key]
        require(row["tree"] == gates[row["mask"]][0], "comparison source")
        summary[key] = row["mask"]
    summary["patch_sha256"] = sha(pairs["patch"].encode())
    summary["patch_bytes"] = len(pairs["patch"].encode())
    return {
        "plan": plan,
        "report": sha(report),
        "trials": trials,
        "native": native,
        "observed": dict(costs),
        "residual": report["residual"],
        "pair": summary,
        "cost": report["cost"],
        "seconds": report["wall_seconds"],
        "attempts": report["attempts"],
        "fixture": sha(FIXTURE.read_bytes()),
    }


def verify(data, root=None):
    masks = universe(data["plan"])
    trials = data["trials"]
    expected = [0, 63, *sorted(masks - {0, 63}, key=lambda m: (m.bit_count(), m))]
    require(
        [r[0] for r in trials] == expected and len({r[1] for r in trials}) == len(masks),
        "missing or duplicate program",
    )
    require(data["fixture"] == sha(FIXTURE.read_bytes()), "independent fixture changed")
    render = rebuild(root, data["plan"]) if root else None
    checks = {}
    counts = Counter()
    for m, tree, passed, error, index, cached in trials:
        if render:
            require(sha(render(m)) == tree, "different source")
        require(
            type(passed) is int
            and passed in {0, 1, 2}
            and type(cached) is bool
            and type(index) is int
            and 0 <= index < len(data["native"]),
            "invalid trial",
        )
        actual = data["native"][index]
        if isinstance(actual, str):
            require(
                actual == error and actual in {"NameError", "NoMethodError"} and passed == 0,
                "wrong failure",
            )
            counts[actual] += 1
        else:
            require(
                not error
                and len(actual) == 4
                and all(
                    type(a) is bool and type(b) is bool and a == b and price in ("1", "2")
                    for a, b, price in actual
                ),
                "a program distinguished the two pages",
            )
            require(
                actual != GOLD
                and passed == (2 if actual == BASE else 1 if actual == ORIGINAL else 0),
                "two-page disagreement",
            )
            counts[["neither", "both_rebuild", "price_stale"][passed]] += 1
        checks[m] = passed
    require(checks[0] == 2 and checks[63] == 1, "controls")
    witness = min(masks, key=lambda m: (-checks[m].bit_count(), m.bit_count(), m))
    require(
        data["residual"]
        == {
            "scope": "enumerated",
            "witness": witness,
            "missing": [NAMES[0]],
            "preserve": [NAMES[1]],
            "incompatible": NAMES,
            "core_minimum_cardinality": True,
            "drop_witnesses": dict(zip(NAMES, [0, 63], strict=True)),
        },
        "wrong minimum task",
    )
    # Check every legal starting and ending program, including programs a
    # different method might have chosen as its main witness.
    start = [m for m in masks if checks[m] == 2]
    end = [m for m in masks if checks[m] == 1]
    distance, _, a, b = min(((u ^ v).bit_count(), u.bit_count(), u, v) for u in start for v in end)
    pair = data["pair"]
    require(
        (pair["before"], pair["after"]) == (a, b)
        and pair["gains"] == NAMES[:1]
        and pair["losses"] == NAMES[1:]
        and pair["check"] == NAMES[0]
        and pair["add"] == [1 << j for j in range(14) if b & ~a & (1 << j)]
        and pair["remove"] == [1 << j for j in range(14) if a & ~b & (1 << j)],
        "suboptimal pair",
    )
    cost = data["cost"]
    observed = data["observed"]
    historical = read(HERE / "results/fragment-screen.json")[CASE]
    cached = sum(r[-1] for r in trials)
    require(
        cost["total_agent_usd"] == historical["reported_usd"]
        and cost["observed_trace_span_seconds"] == historical["observed_span_s"]
        and cost["recovery_model_calls"] == 0
        and cost["cache_hits"] == cached == observed.get("cached", 0)
        and cost["test_processes"] == len(masks) + 2 - cached == observed["new"]
        and data["attempts"] == sum(not r[-1] for r in trials[2:])
        and math.isclose(cost["test_wall_seconds"], observed["new_s"])
        and observed["replay"] == 3
        and all(math.isfinite(n) and n >= 0 for n in observed.values()),
        "wrong charge",
    )
    print(len(masks), "programs", dict(counts))
    print("shortest from witness", min(m.bit_count() for m in end), "matched", distance, a, b)
    print("last search wall", data["seconds"], "seconds", observed)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, help="materialized partial-file comparison")
    parser.add_argument("--report", type=Path, help="pack a completed enumeration")
    parser.add_argument("--second", type=Path, help="two-page measurements")
    parser.add_argument("--replay", type=Path, help="reproduce --pair receipt")
    parser.add_argument("--file", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.report:
        if not (args.second and args.replay and args.sources):
            parser.error("packing needs --second, --replay and --sources")
        data = collect(read(args.report), args.sources, args.second, read(args.replay))
    else:
        data = json.loads(gzip.decompress(args.file.read_bytes()))
    verify(data, args.sources)
    if args.report:
        with args.file.open("xb") as f:
            f.write(
                gzip.compress(
                    json.dumps(
                        data, sort_keys=True, separators=(",", ":"), allow_nan=False
                    ).encode(),
                    mtime=0,
                )
            )
