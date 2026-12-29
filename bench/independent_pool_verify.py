"""Reconstruct the pytest comparison from source-free observations. No candidate code runs."""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
import math
import re
from collections import Counter
from pathlib import Path

from .evidence import require, sha

METHODS = (
    "select",
    "whole",
    "consensus",
    "greedy",
    "evolve",
    "additive",
    "paired",
    "frozen",
    "adaptive",
    "propagate",
    "compose",
    "rebase",
    "local",
    "peer",
    "local-style",
    "peer-style",
)
CASES = {"7205": (7, 6, 7), "7571": (5, 5, 4)}
# Hash the complete archive roster and the actual node IDs, not just the counts.
ROSTER = {
    "7205": "1582ddcbeb0154ad9be915c058d0aee222559019650581cf8a7b805532400a74",
    "7571": "f7281abed6b51e7828301280a5efe597fadf838af1f27309e615c3c67acafbc3",
}
NODES = {
    "7205": "45175f49216856346693eae9473b11eceed0051d1337a415ffce59403988933e",
    "7571": "0efe471ba4fd934c9cd769c81a53a144921495bec2f0f908800d622736daa001",
}
MODULES = {
    "7205": [
        "testing/test_setuponly.py",
        "29d0f4e35472ce3d7a1db861700d320942e1548cff3e3f5b365afe1276b46569",
    ],
    "7571": [
        "testing/logging/test_fixture.py",
        "aac4fed93b23f94d651e31293c4c7295b8d0ee30deeacdef3374c81c1bd1aefd",
    ],
}


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def checksum(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


def cost(entry):
    require(
        set(entry) == {"cpu", "wall"}
        and all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in entry.values()),
        "duration",
    )
    return Counter(entry)


def measure(row, width):
    require(type(row["bits"]) is int and 0 <= row["bits"] < 1 << width, "check mask")
    require(
        ("load" not in row or row["bits"] == 0) and ("errors" in row or "load" in row),
        "check errors",
    )
    return cost(row["time"])


def verify(data):
    """Recompute the status and cost of every attempt, including unsuccessful searches."""
    require(
        data["methods"] == list(METHODS) and data["budget"] == 8 and data["seed"] == 378, "methods"
    )
    require(
        data["original_usd"] is None
        and data["original_latency"] is None
        and data["recovery_model_calls"] == 0,
        "inference cost",
    )
    require(data["cases"].keys() == CASES.keys(), "case set")
    full_cost = Counter()
    summary = {}
    for n, entry in data["cases"].items():
        submitted, distinct, width = CASES[n]
        full = (1 << width) - 1
        names = entry["checks"]
        require(
            sha({k: entry[k] for k in ("case", "support", "base", "positive", "pool", "checks")})
            == ROSTER[n],
            "different input roster",
        )
        require(
            len(names) == width and len(set(names)) == width and len(entry["pool"]) == 30, "roster"
        )
        require(
            checksum(entry["case"]) and checksum(entry["support"]) and checksum(entry["positive"]),
            "input digest",
        )
        inputs = [r["tree"] for r in entry["pool"].values() if "tree" in r]
        require(
            len(inputs) == submitted
            and len(set(inputs)) == distinct
            and entry["base"] not in inputs,
            "eligibility",
        )
        originals = {entry["base"], *inputs}
        records = entry["observations"]
        repeated = entry["repeats"]
        bits = width + (2 if n == "7571" else 0)
        for row in [
            *records.values(),
            *repeated.values(),
            *entry["initial"].values(),
            entry["control"],
        ]:
            full_cost.update(measure(row, bits))
        require(
            entry["control"]["bits"] & full == full
            and entry["initial"].keys() == {"base", "head"}
            and all(records[k]["bits"] & full != full for k in originals),
            "controls or passing input",
        )
        require(entry["initial"]["head"]["bits"] != (1 << bits) - 1, "initial control")
        require(entry["decisions"].keys() == set(METHODS), "missing method")
        seen = set(originals)
        choices = set()
        summary[n] = {}
        for method, decision in entry["decisions"].items():
            extra = decision["trials"]
            selected = decision["selected"]
            require(len(extra) == len(set(extra)) <= 8 and not set(extra) & originals, "budget")
            seen.update(extra)
            choices.add(selected)
            require(
                selected in originals.union(extra) and checksum(decision["patch"]),
                "chosen identity",
            )
            eligible = originals.union(extra)
            scores = {k: records[k]["bits"] & full for k in eligible}
            require(not any(scores[k] == full for k in extra[:-1]), "search after success")
            require(
                scores[selected].bit_count() == max(x.bit_count() for x in scores.values()),
                "closest witness",
            )
            success = scores[selected] == full
            require(not success or selected == extra[-1], "bad nomination")
            require(
                decision["public"] is success
                and repeated[selected]["bits"] == records[selected]["bits"],
                "recheck",
            )
            missing = [name for i, name in enumerate(names) if not scores[selected] & (1 << i)]
            require(missing == decision["missing"], "gap")
            rule = decision["rule"]
            if method in ("peer", "local", "peer-style", "local-style") and success:
                require(rule["consumer"] in inputs, "consumer")
                if rule["rule"] == "link":
                    provider = rule["provider"]
                    require(
                        (provider in inputs and provider != rule["consumer"])
                        if method.startswith("peer")
                        else provider is None,
                        "provider",
                    )
                    require(
                        (
                            method.endswith("-style")
                            and rule["keyword"] is not None
                            and rule["usage"] > 0
                        )
                        or (rule["keyword"] is None and rule["usage"] == 0),
                        "keyword support",
                    )
                else:
                    require(rule["rule"] == "getter" and "provider" not in rule, "rule")
            per_method = cost(decision["planning"])
            full_cost.update(per_method)
            for key in eligible:
                per_method.update(cost(records[key]["time"]))
            per_method.update(cost(repeated[selected]["time"]))
            summary[n][method] = {
                "proposals": len(extra),
                "nominated": success,
                "seconds": round(per_method["wall"], 3),
                "cpu": round(per_method["cpu"], 3),
            }
        require(
            set(records) == seen and set(repeated) == choices and all(map(checksum, seen)),
            "unaccounted tree",
        )
    duration = cost(data["total"])
    require(all(full_cost[k] <= duration[k] + 0.01 for k in duration), "total timing")
    return summary


def official(event, expected):
    """Separate module load failures from failed assertions and runner errors."""
    require(checksum(event["patch"]), "patch digest")
    if "startup" in event:
        require(
            event["passed"] is False
            and event["startup"] == "AttributeError"
            and type(event["line"]) is int
            and event["line"] > 0
            and checksum(event["log_digest"])
            and not {"load", "names", "failed"}.intersection(event),
            "startup failure",
        )
    elif "load" in event:
        require(
            event["passed"] is False
            and event["load"]
            in {
                "NameError",
                "ImportError",
                "SyntaxError",
                "IndentationError",
                "ModuleNotFoundError",
                "TypeError",
                "AttributeError",
            },
            "import status",
        )
        require("names" not in event, "tests after failed import")
    else:
        failed = event["failed"]
        require(
            event["names"] == expected
            and failed == sorted(set(failed))
            and set(failed) <= set(expected),
            "test coverage",
        )
        require(
            event["passed"] is (not failed) and checksum(event["log_digest"]), "upstream verdict"
        )
    return cost(event["time"])


def check_cover(origin, originals):
    if origin is None:
        return
    matrix = origin["origins"]
    cover = origin["cover"]
    assignments = cover["by_run"]
    require(matrix and assignments and set(assignments) <= originals, "edit sources")
    require(
        Counter(k for edits in assignments.values() for k in edits) == Counter(matrix.keys()),
        "edit partition",
    )
    for key, edits in assignments.items():
        require(
            all(key in matrix[edit] and set(matrix[edit]) <= originals for edit in edits),
            "unobserved edit",
        )
    require(cover["minimum_cardinality"] is True, "unproven minimum")
    for subset in itertools.combinations(originals, len(assignments) - 1):
        require(any(set(subset).isdisjoint(source) for source in matrix.values()), "shorter cover")


def verified(public, grade, attribution=None, stress=None):
    raw = load(public)
    summary = verify(raw)
    source_id = sha(public.read_bytes())
    documents = [load(grade), *[load(path) for path in (attribution, stress) if path]]
    for doc in documents:
        require(doc["public"] == source_id and doc["cases"].keys() == CASES.keys(), "grade binding")
        cost(doc["total"])
    cost(documents[0]["rebuild"])
    require(documents[0]["tests"] == MODULES, "changed test modules")
    for case, entries in summary.items():
        info = raw["cases"][case]
        data = documents[0]["cases"][case]
        names = data["control"]["names"]
        require(
            names == sorted(set(names)) and sha(names) == NODES[case],
            "module coverage",
        )
        controls = official(data["base"], names) + official(data["control"], names)
        require(
            data["base"]["patch"] == sha(b"")
            and data["base"].get("failed")
            and data["control"]["passed"],
            "broken controls",
        )
        originals = {r["tree"] for r in info["pool"].values() if "tree" in r}
        require(originals == data["originals"].keys(), "missing donor")
        donor_cost = sum((official(e, names) for e in data["originals"].values()), Counter())
        passed = any(e["passed"] for e in data["originals"].values())
        choices = {e["selected"] for e in info["decisions"].values() if e["public"]}
        require(
            choices == data["nominations"].keys() and not originals.intersection(choices),
            "omitted or repeated nominee",
        )
        if attribution:
            ledger = documents[1]["cases"][case]
            require(
                ledger["selected"].keys() == choices
                and ledger["files"].keys() == info["pool"].keys(),
                "archive coverage",
            )
            for name, file in ledger["files"].items():
                original = info["pool"][name]
                require(
                    file["reported"] is (original.get("exclude") == "reported pass"),
                    "different baseline",
                )
                if "tree" in original:
                    require(file["tree"] == original["tree"], "different original")
                if "tree" in file:
                    require(
                        checksum(file["tree"])
                        and (file["syntax"] is None or checksum(file["syntax"])),
                        "file digest",
                    )
                else:
                    require(
                        file["exclude"] in {"missing", "unapplied", "other path"},
                        "comparison status",
                    )
            for row in ledger["selected"].values():
                require(checksum(row["syntax"]), "nominee syntax")
                check_cover(row["raw"], originals)
        if stress:
            extra = documents[-1]["cases"][case]
            require(extra.keys() == choices | {"base", "head"}, "stress coverage")
            for diag in extra.values():
                cost(diag["time"])
                require(
                    len(diag["tests"]) == 32 and all(type(x) is bool for x in diag["tests"]),
                    "diagnostic population",
                )
                if case == "7205":
                    require(
                        all(map(checksum, diag["display"]))
                        and (not all(diag["tests"]) or len(diag["display"]) == 64),
                        "display",
                    )
        for method, entry in entries.items():
            decision = info["decisions"][method]
            cost_ = donor_cost.copy()
            candidate = decision["selected"]
            status = "input passed" if passed else "miss"
            if entry["nominated"]:
                first, second = data["nominations"][candidate]
                for trial in (first, second):
                    cost_.update(official(trial, names))
                    require(trial["patch"] == decision["patch"], "applied a different patch")
                require(
                    first.get("failed") == second.get("failed")
                    and first.get("startup") == second.get("startup")
                    and first.get("load") == second.get("load"),
                    "unstable nominee",
                )
                if not passed:
                    status = "recovered" if first["passed"] else "rejected"
                if attribution:
                    reference = ledger["selected"][candidate]
                    if method == "whole" or (
                        method == "peer" and decision["rule"]["rule"] == "link"
                    ):
                        require(reference["raw"] is not None, "missing edit proof")
                    archive = ledger["files"].values()
                    entry["matches"] = sum(r.get("tree") == candidate for r in archive)
                    entry["syntax_matches"] = sum(
                        r.get("syntax") == reference["syntax"] for r in archive
                    )
                    if reference["raw"]:
                        entry["raw_contributors"] = len(reference["raw"]["cover"]["by_run"])
                if stress:
                    row = extra[candidate]
                    entry["supplement"] = sum(row["tests"])
                    if case == "7205":
                        entry["display_matches"] = sum(
                            a == b for a, b in zip(row["display"], extra["head"]["display"])
                        )
            entry.update(
                status=status,
                verification_wall=round(cost_["wall"], 3),
                verification_cpu=round(cost_["cpu"], 3),
                combined_wall=round(entry["seconds"] + cost_["wall"], 3),
                combined_cpu=round(entry["cpu"] + cost_["cpu"], 3),
                control_wall=round(controls["wall"], 3),
                control_cpu=round(controls["cpu"], 3),
            )
    return summary


def accounting(public, grade, attribution, stress, charges):
    """Check independent CLI receipts and process times against the four records."""
    paths = {"public": public, "grade": grade, "attribution": attribution, "stress": stress}
    require(
        charges["records"] == {k: sha(p.read_bytes()) for k, p in paths.items()},
        "cost record identity",
    )
    phases = charges["commands"]
    methods = {"adaptive", "whole"}
    require(
        phases.keys() == paths.keys() | methods | {"preflight", "interrupted", "replay"}
        and charges["cli"].keys() == methods,
        "missing process",
    )
    total = sum((cost(e) for e in phases.values()), Counter())
    native = load(grade)
    for stage, prior in zip(("preflight", "interrupted"), native["previous"], strict=True):
        require(cost(prior["time"]) == phases[stage], "omitted interrupted cost")
    crash = native["previous"][1]
    require(
        crash["completed"] == 21
        and crash["failure"] == "startup"
        and native["cases"]["7571"]["originals"][crash["program"]].get("startup")
        == "AttributeError",
        "different startup error",
    )
    for key, path in paths.items():
        require(cost(load(path)["total"]) <= Counter(phases[key]), "time outside process")
    case = load(public)["cases"]["7205"]
    trees = {name: item["tree"] for name, item in case["pool"].items() if "tree" in item}
    selected = load(attribution)["cases"]["7205"]["selected"]
    for method, receipt in charges["cli"].items():
        decision = case["decisions"][method]
        require(
            receipt["public"] == charges["records"]["public"]
            and receipt["method"] == method
            and receipt["tree"] == decision["selected"]
            and receipt["patch"] == decision["patch"]
            and receipt["attempts"] == len(decision["trials"]),
            "changed CLI decision",
        )
        claims = receipt["contributors"]
        origins = selected[receipt["tree"]]["raw"]["origins"]
        check_cover(
            {
                "origins": {
                    k: [run for run, t in trees.items() if t in allowed]
                    for k, allowed in origins.items()
                },
                "cover": claims,
            },
            set(trees),
        )
        values = receipt["cost"]
        require(
            values["recovery_model_calls"] == values["cache_hits"] == 0
            and values["agent_elapsed_seconds"] is values["total_agent_usd"] is None
            and values["runs"] == len(trees)
            and set(values["unpriced_runs"]) == set(values["untimed_runs"]) == trees.keys()
            and values["test_processes"] == len(set(trees.values())) + 3 + receipt["attempts"],
            "missing CLI cost",
        )
        order = ["init"] + ["ingest"] * len(trees) + ["recover", "audit", "verify"]
        require([e["step"] for e in receipt["cli"]] == order, "incomplete CLI")
        steps = sum((cost({"cpu": e["cpu"], "wall": e["wall"]}) for e in receipt["cli"]), Counter())
        require(
            steps <= cost(receipt["total"]) <= Counter(phases[method])
            and 0 < values["test_wall_seconds"] <= receipt["cli"][-3]["wall"],
            "CLI durations",
        )
    return {k: round(v, 2) for k, v in total.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("--grade", type=Path)
    parser.add_argument("--attribution", type=Path)
    parser.add_argument("--stress", type=Path)
    parser.add_argument("--costs", type=Path, help="published process accounting and CLI checks")
    args = parser.parse_args()
    if args.costs and not (args.grade and args.attribution and args.stress):
        parser.error("--costs requires --grade, --attribution and --stress")
    if not args.grade and (args.attribution or args.stress):
        parser.error("a grade is required to compare supplements")
    outcome = (
        verified(args.public, args.grade, args.attribution, args.stress)
        if args.grade
        else verify(load(args.public))
    )
    if args.costs:
        totals = accounting(
            args.public, args.grade, args.attribution, args.stress, load(args.costs)
        )
        outcome = {"cases": outcome, "process_seconds": totals}
    print(json.dumps(outcome, indent=2))
