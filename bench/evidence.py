"""Publish a compact, source-free record and check study accounting.

This module intentionally uses the standard library only. It rederives
measurements from the per-tree records instead of trusting the leaderboard.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEV = {"14315", "19783"}
REGRADE = {"1921", "14531"}


def read(path):
    return json.loads(path.read_bytes())


def sha(value):
    if not isinstance(value, bytes):
        value = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    return hashlib.sha256(value).hexdigest()


def require(truth, why):
    if not truth:
        raise ValueError(why)


def save(path, data, lines=False):
    path.parent.mkdir(exist_ok=True, parents=True)
    if lines:
        encoded = "".join(
            json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
            for row in data
        )
    else:
        encoded = json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"
    path.write_text(encoded)
    print(path.name, len(encoded), "bytes")


def gate(rec):
    result = {
        k: rec[k]
        for k in ("passed", "executed", "skipped", "seconds", "cpu", "log_digest", "patch")
        if k in rec
    }
    result["build_failure"] = rec["errors"] == ["build"]
    result["failures"] = len(rec["failed"])
    result["errors"] = len(rec["errors"])
    if "repeat" in rec:
        result["repeat"] = gate(rec["repeat"])
    require(
        rec["passed"] == (rec["executed"] > 0 and not rec["errors"] and not rec["failed"]),
        "inconsistent independent verdict",
    )
    return result


def historical_row(folder, control):
    obj = read(folder / "result.json")
    pin = read(folder / "identity.json")
    sealed = read(folder / "sealed.json")
    require(sha(pin) == obj["identity"], f"pin drift {folder}")
    require(pin["task"]["id"] == obj["instance"], "wrong instance")
    require(control["base"] == obj["base"] and control["eligible"], "uncalibrated base")
    tests = obj["tests"]
    base = obj["base"]
    require(not tests[base]["passed"], "passing base")
    inputs = {r["tree"] for r in obj["pool"].values() if "tree" in r}
    failed = all(not tests[k]["passed"] for k in inputs)
    require(failed == obj["all_inputs_failed"] and inputs, "input verdicts")
    probes = obj["probes"]
    keys = sorted(probes)
    require(all(k == v["tree"] for k, v in probes.items()), "probe tree")
    require(all(k == v["tree"] for k, v in tests.items()), "gate tree")
    require([m["method"] for m in sealed] == pin["methods"], "wrong methods")
    result = {}
    for before, m in zip(sealed, obj["methods"], strict=True):
        require(before == {k: m[k] for k in before}, "pre-gate decision changed")
        trace = m["trace"]
        trees = [step["tree"] for step in trace]
        initial = {base} | inputs
        require(set(trees[: len(initial)]) == initial, "input pool omitted")
        require(len(set(trees)) == len(trees) == m["calls"], "duplicate charge")
        require(len(trees) - len(initial) == m["attempts"] <= pin["budget"], "proposal charge")
        for step in trace:
            p = probes[step["tree"]]
            require(p["bits"] == step["passed"], "outcome mismatch")
            require(
                p["seconds"] == step["duration"] and p["cpu"] == step["cpu"], "duration mismatch"
            )
        key = m["solution"]
        ok = bool(key and tests[key]["passed"])
        if key:
            require(key in trees and all(probes[key]["checks"].values()), "unobserved winner")
            require(tests[key]["patch"] == probes[key]["patch"], "different patch under test")
        if ok:
            require(tests[key]["repeat"]["passed"], "unconfirmed winner")
            require(
                sha((folder / (key + ".patch")).read_bytes()) == tests[key]["patch"], "patch drift"
            )
        novel = ok and key not in initial and failed
        require((ok, novel) == (m["accepted"], m["novel"]), "recovery classification")
        charged = [tests[k] for k in initial | ({key} if key else set())]
        if ok:
            charged.append(tests[key]["repeat"])
        elapsed = sum(probes[k]["seconds"] for k in trees) + m["planner_seconds"]
        verification = sum(e["seconds"] for e in charged)
        cpu = sum(probes[k]["cpu"] for k in trees) + sum(e["cpu"] for e in charged)
        require(math.isclose(elapsed, m["seconds"]), "probe seconds")
        require(math.isclose(verification, m["audit_seconds"]), "gate seconds")
        require(math.isclose(cpu, m["audited_cpu"]), "CPU seconds")
        row = {
            "trace": [keys.index(k) for k in trees],
            "answer": keys.index(key) if key else None,
            "attempts": m["attempts"],
            "status": m["status"],
            "first_hit": m.get("first_hit", m["attempts"] if key else None),
            "accepted": ok,
            "novel": novel,
            "gate_rejected": bool(key and not ok),
            "planner_s": m["planner_seconds"],
            "search_s": elapsed,
            "audit_s": verification,
            "child_cpu_s": cpu,
            "gate_calls": len(charged),
            "probe_calls": len(trees),
        }
        if m.get("donors"):
            row["donors"] = m["donors"]
        if m.get("residual"):
            row["missing"] = m["residual"]["missing"]
            row["scope"] = m["residual"]["scope"]
        result[m["method"]] = row
    return {
        "instance": obj["instance"],
        "identity": obj["identity"],
        "phase": "development" if pin["case"] in DEV else "transfer",
        "base": base,
        "pool": obj["pool"],
        "all_inputs_failed": failed,
        "shared_wall_s": obj["elapsed"],
        "positive": gate(control["oracle"]["positive"]),
        "gates": {k: gate(v) for k, v in tests.items()},
        "probes": [
            {"tree": k, **{f: probes[k][f] for f in ("patch", "bits", "seconds", "cpu")}}
            for k in keys
        ],
        "methods": result,
    }


def histories(root, out, production=False):
    data = []
    for case in read(ROOT / "sources.json")["tasks"]:
        study = (
            "production"
            if production
            else (
                "development-recheck"
                if case in DEV
                else "regrade"
                if case in REGRADE
                else "transfer"
            )
        )
        controls = read(root / "controls" / (case + ".json"))
        data.append(historical_row(root / study / case, controls))
    name = "production" if production else "historical"
    save(out / f"{name}.jsonl", data, lines=True)
    print("eligible", sum(sum("tree" in s for s in r["pool"].values()) for r in data))
    print("all failed", sum(r["all_inputs_failed"] for r in data))
    for arm in sorted(data[0]["methods"]):
        results = [r["methods"][arm] for r in data]
        print(
            arm,
            {
                k: round(sum(m[k] for m in results), 3)
                for k in (
                    "accepted",
                    "novel",
                    "gate_rejected",
                    "attempts",
                    "probe_calls",
                    "gate_calls",
                    "search_s",
                    "audit_s",
                    "child_cpu_s",
                )
            },
        )


def controlled(root, out, revised=False):
    folder = root / ("second" if revised else "controlled")
    phase = "fresh" if revised else "test"
    policy = read(folder / "policy.json")
    train = read(folder / "train.json")
    test = read(folder / f"{phase}.json")
    require(test["policy"] == train["policy"] == sha(policy), "policy mismatch")
    rows = test["rows"]
    require(len(rows) == (144 if revised else 72), "incomplete transfer")
    require(not {r["task"] for r in train["rows"]} & {r["task"] for r in rows}, "overlap")
    require(all(r["faulty"] for r in rows), "nonfailure included")
    print(
        phase,
        "tasks",
        len({r["task"] for r in rows}),
        "solved inputs",
        sum(r["original_pass"] for r in rows),
    )
    data = []
    for row in rows:
        item = {k: v for k, v in row.items() if k != "methods"}
        item["methods"] = {}
        for arm, m in row["methods"].items():
            require(m["novel"] == (m["passed"] and not row["original_pass"]), "novelty mismatch")
            require(m["queries"] >= m["extra"] and m["extra"] <= 8, "query mismatch")
            item["methods"][arm] = {
                "result": m["result"],
                "status": m["status"],
                "passed": m["passed"],
                "exact": m["exact"],
                "queries": m["queries"],
                "extra": m["extra"],
                "wall": m["total"]["wall"],
                "cpu": m["total"]["cpu"],
            }
        data.append(item)
    for arm in rows[0]["methods"]:
        s = Counter()
        for r in rows:
            m = r["methods"][arm]
            s.update({k: m[k] for k in ("passed", "novel", "gate_rejected", "queries", "extra")})
            s.update(m["total"])
            s["novel_exact"] += m["novel"] and m["exact"]
        print(arm, {k: round(v, 3) for k, v in s.items()})
    save(out / (phase + ".jsonl"), data, lines=True)
    save(
        out / (phase + "-fit.json"),
        {"train": train["elapsed"], "evaluation": test["elapsed"], "policy": policy},
    )


def routing(root, out):
    for raw in (True, False):
        name = "routing-results" if raw else "routing-clean"
        obj = read(root / f"{name}.json")
        for stats in obj["plans"].values():
            rows = stats.pop("outcomes")
            stats["outcomes_sha256"] = sha(rows)
            for label, total in stats["stats"].items():
                actions = [r["methods"][label] for r in rows]
                require(len(actions) == obj["cases"], "count")
                require(sum(r["solved"] for r in actions) == total["solved"], "resolved")
                require(math.isclose(sum(r["usd"] for r in actions), total["cost"]), "cost")
                require(sum(r["calls"] for r in actions) == total["api_calls"], "calls")
        save(out / ("quarantined.json" if raw else "routing.json"), obj)
    save(out / "frontier.json", read(root / "frontier.json"))


def portfolio(root, out):
    for panel in ("swe", "terminal", "astra", "neon"):
        details = read(root / "december" / (panel + "-decisions.json"))
        data = read(root / "december" / (panel + ".json"))
        for variant, decisions in details.items():
            require(data["variants"][variant]["decisions"] == sha(decisions), "replay digest")
            require(len(decisions) == data["tasks"], "replay count")
        save(out / ("portfolio-" + panel + ".json"), data)


def recent(root, out):
    traces = read(root / "trace-results.json")
    structural = read(root / "screen.json")
    require(len(traces) == 10 and len(structural) == 23, "run count")
    cases = {}
    for case in ("18211", "13798", "15875"):
        folder = root / "recent" / case
        rec = read(folder / "results.json")
        before = read(folder / "sealed.json")
        decision = rec["search"]
        require(before == {k: decision[k] for k in before}, "screen outcome drift")
        require(
            set(rec["passing"]) == {k for k, r in rec["tests"].items() if r["passed"]}, "reachable"
        )
        require(len(rec["tests"]) == decision["universe"], "unexpected non-unique masks")
        cases[case] = {
            "identity": rec["identity"],
            "inputs": rec["input_trees"],
            "controls": {k: gate(r) for k, r in rec["controls"]["oracle"].items()},
            "gates": {k: gate(r) for k, r in rec["tests"].items()},
            "search": {
                k: decision[k]
                for k in (
                    "status",
                    "attempts",
                    "solution",
                    "accepted",
                    "novel",
                    "seconds",
                    "audit_seconds",
                    "audited_cpu",
                )
            },
        }
    save(
        out / "trajectories.json", {"screen": structural, "imports": traces, "enumerations": cases}
    )


def transfer(root, out):
    data = []
    for case in read(ROOT / "sources.json")["transfer"]:
        folder = root / "regate" / case
        pin = read(folder / "identity.json")
        previous = root / ("prospective-clean" if case == "14631" else "prospective") / case
        require(pin["sealed"] == sha(read(previous / "sealed.json")), "regrade changed decision")
        if case == "14631":
            for saved in (root / "prospective" / case).glob("probe-*.json"):
                require(
                    read(saved)["checks"] == read(previous / saved.name)["checks"], "stdout drift"
                )
        data.append(historical_row(folder, read(root / "regate-controls" / (case + ".json"))))
    save(out / "transfer.jsonl", data, lines=True)


def challenges(root, out):
    records = {}
    for case in sorted(DEV):
        data = read(root / "challenge" / case / "result.json")
        require(
            data["script"] == sha((ROOT / "challenge_cases.py").read_bytes()), "challenge changed"
        )
        for r in data["cases"].values():
            require(
                bool(r["mismatches"]) == (r["observations"] != data["reference"]),
                "different verdict",
            )
        for k in ("production", "development-recheck"):
            study = read(root / k / case / "result.json")
            for m in study["methods"]:
                if m["novel"]:
                    require(
                        data["answers"][k + "/" + m["method"]] == m["solution"], "changed candidate"
                    )
        records[case] = data
    save(out / "challenge.json", records)


def stream(root, out):
    rows = [json.loads(line) for line in (root / "stream.jsonl").read_bytes().splitlines()]
    require(len(rows) == len({(x["kernel"], x["seed"]) for x in rows}) == 216, "stream count")
    for x in rows:
        require(12400 <= x["seed"] < 12424, "seed")
        for label, item in x["methods"].items():
            require(item["extra"] <= 12 and item["workers"] <= 4, "budget")
            require(not item["retained"] or label == "carry", "retained data")
            item["rounds_digest"] = sha(item.pop("rounds"))
    save(out / "stream.jsonl", rows, lines=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "study",
        choices=[
            "historical",
            "production",
            "controlled",
            "routing",
            "portfolio",
            "recent",
            "challenge",
            "transfer",
            "stream",
        ],
    )
    p.add_argument("--root", type=Path, default=Path("work"))
    p.add_argument("--out", type=Path, default=Path("work/report"))
    args = p.parse_args()
    studies = {
        "portfolio": portfolio,
        "recent": recent,
        "challenge": challenges,
        "stream": stream,
        "transfer": transfer,
    }
    if args.study in studies:
        studies[args.study](args.root, args.out)
    elif args.study == "controlled":
        controlled(args.root, args.out)
        controlled(args.root, args.out, True)
    elif args.study == "routing":
        routing(args.root, args.out)
    else:
        histories(args.root, args.out, args.study == "production")


if __name__ == "__main__":
    main()
