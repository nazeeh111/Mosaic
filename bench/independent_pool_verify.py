"""Reconstruct the pytest comparison from source-free observations. No candidate code runs."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import re
from collections import Counter
from pathlib import Path

from .evidence import read, require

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
LOCK = read(Path(__file__).with_name("independent_pool_inputs.json"))
CASES = {"7205": (7, 6, 7), "7571": (5, 5, 4)}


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
                else:
                    require(rule["rule"] == "getter", "rule")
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(load(args.public)), indent=2))
