"""Recount Requests gates, observed trials and charges without importing Mosaic."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECORD = HERE / "results" / "guards.json.gz"
METHODS = ("adaptive", "paired", "additive", "greedy", "whole", "consensus", "evolve", "random")
NAMES = ("get", "head", "payload", "empty-post")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def sha(value):
    return hashlib.sha256(encode(value)).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pack(study, cli, screen):
    score = read(study / "score.json")
    locked = read(study / "identity.json")
    require(sha(locked) == score["version"], "changed study")
    for before, after in zip(read(study / "sealed.json"), score["methods"], strict=True):
        require(all(after[k] == v for k, v in before.items()), "decision changed after grading")
    for event in score["upstream"].values():
        event.pop("tail", None)
    for event in score["probes"].values():
        errors = event.pop("errors", {})
        event["error_keys"] = sorted(errors)
    for key, runs in score["grid"].items():
        for i, row in enumerate(runs):
            row["values"] = read(study / f"grid-{key}-{i}.json")["values"]
    calibration = read(study / "calibration.json")
    require(calibration["eligible"], "failed calibration")
    for section in ("oracle", "probe"):
        for row in calibration[section].values():
            row.pop("tail", None)
    proof = read(cli / "summary.json")
    for key, cost in proof["commands"].items():
        require(read(cli / (key + ".json"))["charge"] == cost, "changed CLI cost")
    for key in ("audit", "certification"):
        require(
            read(cli / (key + ".json"))["result"] == proof["audit" if key == "audit" else "gate"],
            "CLI receipt",
        )
    return {
        "study": score,
        "calibration": calibration,
        "pool": read(study / "pool.json"),
        "identity": locked,
        "cli": proof,
        "screen": read(screen),
    }


def reference():
    """An independent description of the observed behaviors of the pinned reference."""
    bodies = [[], None, None, [], None, "sample", b"abcde", "q=a%2B+b", [["k", "1"], ["k", "2"]]]
    rows = []
    for method, _, body, explicit in itertools.product(
        ("GET", "HEAD", "POST", "PUT", "PATCH", "OPTIONS", "DELETE"), (0, 1), bodies, (0, 1)
    ):
        if body is None and method in {"GET", "HEAD"}:
            length = "29" if explicit else None
        else:
            length = str(len(body or []))
        rows.append(
            [
                method,
                length,
                "unchanged",
                type(body).__name__,
                body.hex() if isinstance(body, bytes) else body,
            ]
        )
    return rows


def check(data):
    study = data["study"]
    pin = data["identity"]
    require(
        pin["task"] == read(HERE / "sources.json")["tasks"]["1142"]
        and sha(pin) == study["version"],
        "wrong experiment",
    )
    require(
        set(data["pool"]) == set(pin["submissions"]) and len(data["pool"]) == 17, "wrong roster"
    )
    inputs = {name: r["tree"] for name, r in data["pool"].items() if "tree" in r}
    controls = {study["base"], *inputs.values()}
    require(len(inputs) == 6 and len(controls) == 7, "missing or duplicate controls")
    require(study["base"] == data["calibration"]["base"], "base identity")
    screen = data["screen"]
    require(len(screen) == 20 and sum(s["inputs"] for s in screen.values()) == 174, "wrong screen")
    public, oracle, grid = study["probes"], study["upstream"], study["grid"]
    expected = reference()
    require(len(expected) == 252, "wrong reference size")
    for key, runs in grid.items():
        require(len(runs) == (1 if key in controls else 2), "grid confirmations")
        for r in runs:
            values = r["values"]
            require(key == r["tree"] and sha(values) == r["digest"], "changed observations")
            diff = [i for i, (a, b) in enumerate(zip(expected, values, strict=True)) if a != b]
            require(
                diff == r["different"] and (key != "reference" or not diff),
                "incorrect difference list",
            )
    for key, r in public.items():
        require(key == r["tree"] and r["stage"] == "probe", "public identity")
        require(set(r["checks"]) == set(NAMES), "incomplete checks")
        bits = sum(1 << i for i, n in enumerate(NAMES) if r["checks"][n])
        require(bits == r["bits"], "public disagreement")
    for key, r in oracle.items():
        require(
            r["tree"] == key and r["patch"] == public[key]["patch"] == grid[key][0]["patch"],
            "gate identity",
        )
        require(
            r["executed"] == 1 and not r["skipped"] and not r["errors"], "broken upstream check"
        )
        if key not in controls:
            repeat = r["repeat"]
            require(
                repeat["executed"] == 1
                and repeat["passed"] == r["passed"]
                and not repeat["skipped"],
                "failed confirmation",
            )

    def confirmed(key):
        return bool(key and oracle[key]["passed"] and all(not r["different"] for r in grid[key]))

    require(all(public[k]["bits"] != 15 and not confirmed(k) for k in controls), "solved input")
    require(
        sum(oracle[k]["passed"] for k in controls) == 1 and not study["all_failed_upstream"],
        "misstated old gate",
    )
    wanted = [(m, flag) for flag in (True, False) for m in METHODS] + [
        ("whole-guard", True),
        ("single-source", True),
    ]
    result = []
    inspected = set()
    for (name, flag), r in zip(wanted, study["methods"], strict=True):
        require((r["method"], r["expanded"]) == (name, flag), "missing competitor")
        trace = r["trace"]
        order = [t["tree"] for t in trace]
        inspected.update(order)
        require(len(set(order)) == len(order) == r["calls"], "duplicate or missing program")
        require(all(t["passed"] == public[t["tree"]]["bits"] for t in trace), "wrong verdict")
        if name in METHODS:
            require(order[0] == study["base"] and set(order[:7]) == controls, "unmatched inputs")
            require(
                r["seed"] == 378 and r["budget"] == 12 and len(order) - 7 == r["attempts"] <= 12,
                "unmatched budget",
            )
        else:
            require(len(order) == r["attempts"] == 1, "extra diagnostic attempt")
            order = sorted(controls) + order
        winner = next((k for k in order if public[k]["bits"] == 15), None)
        require(
            r["solution"] == winner
            and r.get("first_hit") == (order.index(winner) - 6 if winner else None),
            "selection",
        )
        require(not r["model_calls"] and r["total_agent_usd"] is None, "price attribution")
        require(
            math.isclose(
                r["seconds"],
                r.get("planner_seconds", 0) + sum(public[t["tree"]]["seconds"] for t in trace),
            ),
            "public charge",
        )
        checked = [*sorted(controls), *([winner] if winner else [])]
        suite = [
            o
            for key in checked
            for o in [oracle[key], *([oracle[key]["repeat"]] if "repeat" in oracle[key] else [])]
        ]
        require(math.isclose(r["audit_seconds"], sum(t["seconds"] for t in suite)), "gate charge")
        charges = [*(public[k] for k in order), *suite, *(v for k in checked for v in grid[k])]
        result.append(
            {
                "method": name,
                "expanded": flag,
                "attempts": r["attempts"],
                "evaluations": len(charges),
                "accepted": confirmed(winner),
                "seconds": round(
                    sum(t["seconds"] for t in charges) + r.get("planner_seconds", 0), 2
                ),
                "cpu": round(sum(t["cpu"] for t in charges) + r["planner_cpu"], 2),
            }
        )
    require(inspected == public.keys(), "unaccounted probes")
    top = study["methods"][0]
    require(screen["1142"]["first"] == top["solution"], "wrong screen decision")
    contributors = {name for ids in top["donors"].values() for name in ids}
    withdrawn = study["diagnostics"]["withdraw"]
    require(
        set(withdrawn) == inputs.keys()
        and {k for k, v in withdrawn.items() if not v} == contributors,
        "withdrawal",
    )
    require(top["cross_run_required"] and len(contributors) == 2, "wrong contributors")
    c = data["cli"]
    require(c["tree"] == top["solution"] and c["first"] == 1 and c["attempts"] == 1, "CLI solution")
    require(c["donors"] == top["donors"] and set(c["reenacted"]) == contributors, "CLI donors")
    require(
        all(x["captured"] == 1 and not x["skipped"] for x in c["reenacted"].values()),
        "commit capture",
    )
    require(c["audit"]["decision_replay"] and c["audit"]["consistent"], "CLI audit")
    gate = c["gate"]
    require(gate["new_over_failed_pool"] and gate["report"] == c["report"], "CLI certification")
    require(
        not gate["base"]["passed"] and {r["tree"] for r in gate["inputs"]} == controls,
        "CLI coverage",
    )
    require(len(gate["confirmations"]) == 2 and not c["cost"]["recovery_model_calls"], "CLI replay")
    for row in [gate["base"], *gate["inputs"], *gate["confirmations"]]:
        key = row["tree"]
        require(row["passed"] == confirmed(key) and not row["error"], "CLI gate inconsistency")
        require(
            row["checks"]
            == {"upstream": oracle[key]["passed"], "grid": not grid[key][0]["different"]},
            "CLI measures",
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", type=Path, default=RECORD)
    p.add_argument("--study", type=Path)
    p.add_argument("--cli", type=Path)
    p.add_argument("--screen", type=Path)
    opts = p.parse_args()
    if opts.study:
        payload = pack(opts.study, opts.cli, opts.screen)
        totals = check(payload)
        with opts.record.open("xb") as f:
            f.write(gzip.compress(encode(payload), mtime=0))
    else:
        payload = json.loads(gzip.decompress(opts.record.read_bytes()))
        totals = check(payload)
    print(json.dumps(totals, indent=2))
